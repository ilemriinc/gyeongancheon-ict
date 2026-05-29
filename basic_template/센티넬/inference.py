"""
Sentinel-2 녹조 예측 추론(Inference) 코드
- 새로운 영상에 대한 녹조 예측
- 결과 시각화 및 저장

작성: 2024
"""

import numpy as np
import torch
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from datetime import datetime
from tqdm import tqdm

# 모델 import
from unet_training import UNet


class AlgaePredictor:
    """녹조 예측 클래스"""
    
    def __init__(self, model_path, device=None):
        """
        Parameters
        ----------
        model_path : str
            학습된 모델 가중치 파일 경로
        device : str
            'cuda' or 'cpu'
        """
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        print(f"Using device: {self.device}")
        
        # 모델 로드
        self.model = UNet(in_channels=4, out_channels=1)
        checkpoint = torch.load(model_path, map_location=self.device)
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.model.to(self.device)
        self.model.eval()
        print(f"Model loaded from: {model_path}")
        print(f"  Best Dice Score: {checkpoint.get('val_dice', 'N/A'):.4f}")
    
    def load_sentinel2(self, safe_folder):
        """
        Sentinel-2 영상 로드 및 전처리
        
        Parameters
        ----------
        safe_folder : str or Path
            .SAFE 폴더 경로
            
        Returns
        -------
        tuple : (image_array, profile, date_str)
        """
        safe_folder = Path(safe_folder)
        
        # 날짜 추출
        folder_name = safe_folder.name
        date_str = folder_name.split('_')[2][:8]
        
        # 밴드 파일 찾기
        granule = list((safe_folder / 'GRANULE').glob('L2A_*'))[0]
        img_folder = granule / 'IMG_DATA'
        
        r10m = img_folder / 'R10m'
        r20m = img_folder / 'R20m'
        
        # 밴드 로드
        b03_file = list(r10m.glob('*_B03_10m.jp2'))[0]
        b04_file = list(r10m.glob('*_B04_10m.jp2'))[0]
        b05_file = list(r20m.glob('*_B05_20m.jp2'))[0]
        b08_file = list(r10m.glob('*_B08_10m.jp2'))[0]
        scl_file = list(r20m.glob('*_SCL_20m.jp2'))[0]
        
        # 10m 밴드 로드
        with rasterio.open(b03_file) as src:
            b03 = src.read(1).astype(np.float32)
            profile_10m = src.profile.copy()
        
        with rasterio.open(b04_file) as src:
            b04 = src.read(1).astype(np.float32)
        
        with rasterio.open(b08_file) as src:
            b08 = src.read(1).astype(np.float32)
        
        # 20m 밴드 리샘플링
        with rasterio.open(b05_file) as src:
            b05_20m = src.read(1).astype(np.float32)
            profile_20m = src.profile.copy()
        
        with rasterio.open(scl_file) as src:
            scl_20m = src.read(1).astype(np.float32)
            scl_profile = src.profile.copy()
        
        # 리샘플링
        b05 = self._resample_to_10m(b05_20m, profile_20m, profile_10m)
        scl = self._resample_to_10m(scl_20m, scl_profile, profile_10m)
        scl = np.round(scl).astype(np.uint8)
        
        # 정규화
        b03 = np.clip(b03 / 10000.0, 0, 1)
        b04 = np.clip(b04 / 10000.0, 0, 1)
        b05 = np.clip(b05 / 10000.0, 0, 1)
        b08 = np.clip(b08 / 10000.0, 0, 1)
        
        # 스택
        image = np.stack([b03, b04, b05, b08], axis=0)
        
        return image, profile_10m, scl, date_str
    
    def _resample_to_10m(self, data_20m, profile_20m, profile_10m):
        """20m -> 10m 리샘플링"""
        dst_shape = (profile_10m['height'], profile_10m['width'])
        data_10m = np.empty(dst_shape, dtype=np.float32)
        
        reproject(
            source=data_20m,
            destination=data_10m,
            src_transform=profile_20m['transform'],
            src_crs=profile_20m['crs'],
            dst_transform=profile_10m['transform'],
            dst_crs=profile_10m['crs'],
            resampling=Resampling.bilinear
        )
        
        return data_10m
    
    def predict_patches(self, image, patch_size=256, overlap=64):
        """
        패치 단위 예측 후 병합
        
        Parameters
        ----------
        image : numpy array
            (4, H, W) 형태의 입력 이미지
        patch_size : int
            패치 크기
        overlap : int
            패치 간 겹침 크기 (경계 부드럽게 처리)
            
        Returns
        -------
        numpy array : (H, W) 예측 확률 맵
        """
        _, h, w = image.shape
        stride = patch_size - overlap
        
        # 출력 배열 (가중 평균용)
        prediction = np.zeros((h, w), dtype=np.float32)
        weight = np.zeros((h, w), dtype=np.float32)
        
        # 가중치 마스크 (중앙에 높은 가중치)
        weight_patch = self._create_weight_mask(patch_size)
        
        # 패딩 (가장자리 처리)
        pad_h = (patch_size - h % stride) % stride
        pad_w = (patch_size - w % stride) % stride
        
        image_padded = np.pad(
            image, 
            ((0, 0), (0, pad_h), (0, pad_w)), 
            mode='reflect'
        )
        
        _, h_pad, w_pad = image_padded.shape
        
        # 패치별 예측
        with torch.no_grad():
            for y in tqdm(range(0, h_pad - patch_size + 1, stride), desc="Predicting"):
                for x in range(0, w_pad - patch_size + 1, stride):
                    # 패치 추출
                    patch = image_padded[:, y:y+patch_size, x:x+patch_size]
                    patch_tensor = torch.from_numpy(patch).unsqueeze(0).float().to(self.device)
                    
                    # 예측
                    pred = self.model(patch_tensor)
                    pred = pred.squeeze().cpu().numpy()
                    
                    # 결과 누적
                    y_end = min(y + patch_size, h)
                    x_end = min(x + patch_size, w)
                    y_patch_end = y_end - y
                    x_patch_end = x_end - x
                    
                    if y < h and x < w:
                        prediction[y:y_end, x:x_end] += pred[:y_patch_end, :x_patch_end] * weight_patch[:y_patch_end, :x_patch_end]
                        weight[y:y_end, x:x_end] += weight_patch[:y_patch_end, :x_patch_end]
        
        # 가중 평균
        prediction = prediction / (weight + 1e-6)
        
        return prediction
    
    def _create_weight_mask(self, size):
        """중앙에 높은 가중치를 가진 마스크 생성"""
        x = np.linspace(-1, 1, size)
        xx, yy = np.meshgrid(x, x)
        weight = 1 - np.sqrt(xx**2 + yy**2) / np.sqrt(2)
        weight = np.clip(weight, 0.1, 1)
        return weight
    
    def apply_water_mask(self, prediction, scl):
        """
        물 영역 마스크 적용
        
        Parameters
        ----------
        prediction : numpy array
            예측 확률 맵
        scl : numpy array
            Scene Classification Layer
            
        Returns
        -------
        numpy array : 마스킹된 예측 맵
        """
        # 물 영역 (SCL=6)
        water_mask = (scl == 6)
        
        # 구름/그림자 영역
        cloud_mask = np.isin(scl, [3, 8, 9, 10])
        
        # 마스킹
        result = prediction.copy()
        result[~water_mask] = np.nan  # 비물 영역
        result[cloud_mask] = np.nan   # 구름 영역
        
        return result, water_mask, cloud_mask
    
    def predict(self, safe_folder, output_dir=None, threshold=0.5):
        """
        전체 예측 파이프라인
        
        Parameters
        ----------
        safe_folder : str
            Sentinel-2 .SAFE 폴더 경로
        output_dir : str
            결과 저장 디렉토리 (None이면 저장 안함)
        threshold : float
            녹조 판정 임계값
            
        Returns
        -------
        dict : 예측 결과
        """
        safe_folder = Path(safe_folder)
        print(f"\n{'='*60}")
        print(f"Processing: {safe_folder.name}")
        print('='*60)
        
        # 데이터 로드
        print("Loading Sentinel-2 data...")
        image, profile, scl, date_str = self.load_sentinel2(safe_folder)
        print(f"  Image shape: {image.shape}")
        print(f"  Date: {date_str}")
        
        # 예측
        print("Running prediction...")
        prediction = self.predict_patches(image, patch_size=256, overlap=64)
        
        # 마스킹
        prediction_masked, water_mask, cloud_mask = self.apply_water_mask(prediction, scl)
        
        # 통계
        valid_pixels = ~np.isnan(prediction_masked)
        algae_pixels = (prediction_masked > threshold) & valid_pixels
        
        stats = {
            'date': date_str,
            'total_water_pixels': int(water_mask.sum()),
            'valid_pixels': int(valid_pixels.sum()),
            'cloud_pixels': int(cloud_mask.sum()),
            'algae_pixels': int(algae_pixels.sum()),
            'algae_ratio': float(algae_pixels.sum() / (valid_pixels.sum() + 1e-6) * 100),
            'mean_probability': float(np.nanmean(prediction_masked)),
            'max_probability': float(np.nanmax(prediction_masked))
        }
        
        print(f"\nResults:")
        print(f"  Water pixels: {stats['total_water_pixels']:,}")
        print(f"  Cloud pixels: {stats['cloud_pixels']:,}")
        print(f"  Algae pixels: {stats['algae_pixels']:,}")
        print(f"  Algae ratio: {stats['algae_ratio']:.2f}%")
        print(f"  Mean probability: {stats['mean_probability']:.4f}")
        
        # 저장
        if output_dir:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # GeoTIFF 저장
            self._save_geotiff(
                prediction_masked, profile,
                output_dir / f'{date_str}_algae_prediction.tif'
            )
            
            # 시각화 저장
            self._visualize_result(
                image, prediction_masked, water_mask, cloud_mask,
                date_str, output_dir / f'{date_str}_visualization.png'
            )
            
            print(f"\nSaved to: {output_dir}")
        
        return {
            'prediction': prediction_masked,
            'water_mask': water_mask,
            'cloud_mask': cloud_mask,
            'stats': stats
        }
    
    def _save_geotiff(self, data, profile, filepath):
        """GeoTIFF로 저장"""
        out_profile = profile.copy()
        out_profile.update(count=1, dtype='float32', nodata=np.nan)
        
        with rasterio.open(filepath, 'w', **out_profile) as dst:
            dst.write(data, 1)
    
    def _visualize_result(self, image, prediction, water_mask, cloud_mask, 
                          date_str, filepath):
        """결과 시각화"""
        fig, axes = plt.subplots(2, 2, figsize=(14, 12))
        
        # RGB 합성 (B04, B03, B02 -> R, G, B 근사)
        # 실제로는 B04(Red), B03(Green), B02(Blue)이지만 여기선 B04, B03만 있음
        # False color: NIR-Red-Green
        rgb = np.stack([
            np.clip(image[3] * 2, 0, 1),  # B08 (NIR)
            np.clip(image[1] * 2, 0, 1),  # B04 (Red)
            np.clip(image[0] * 2, 0, 1),  # B03 (Green)
        ], axis=-1)
        
        axes[0, 0].imshow(rgb)
        axes[0, 0].set_title(f'False Color (NIR-R-G)\n{date_str}')
        axes[0, 0].axis('off')
        
        # 물 마스크
        axes[0, 1].imshow(water_mask, cmap='Blues')
        axes[0, 1].set_title('Water Mask (from SCL)')
        axes[0, 1].axis('off')
        
        # 녹조 예측
        cmap = plt.cm.RdYlGn_r
        cmap.set_bad(color='lightgray')
        im = axes[1, 0].imshow(prediction, cmap=cmap, vmin=0, vmax=1)
        axes[1, 0].set_title('Algae Probability')
        axes[1, 0].axis('off')
        plt.colorbar(im, ax=axes[1, 0], fraction=0.046)
        
        # 녹조 분류 (threshold=0.5)
        algae_class = np.zeros_like(prediction)
        algae_class[prediction > 0.5] = 1
        algae_class[np.isnan(prediction)] = np.nan
        
        cmap2 = mcolors.ListedColormap(['blue', 'green'])
        cmap2.set_bad(color='lightgray')
        axes[1, 1].imshow(algae_class, cmap=cmap2, vmin=0, vmax=1)
        axes[1, 1].set_title('Algae Classification (threshold=0.5)\nBlue=Water, Green=Algae')
        axes[1, 1].axis('off')
        
        plt.suptitle(f'Algae Detection Result - {date_str}', fontsize=14, y=1.02)
        plt.tight_layout()
        plt.savefig(filepath, dpi=150, bbox_inches='tight')
        plt.close()


def batch_predict(sentinel_dir, model_path, output_dir, 
                  start_date=None, end_date=None):
    """
    여러 영상에 대해 일괄 예측
    
    Parameters
    ----------
    sentinel_dir : str
        Sentinel-2 .SAFE 폴더들이 있는 디렉토리
    model_path : str
        학습된 모델 경로
    output_dir : str
        결과 저장 디렉토리
    start_date : str
        시작 날짜 (YYYYMMDD)
    end_date : str
        종료 날짜 (YYYYMMDD)
    """
    sentinel_dir = Path(sentinel_dir)
    output_dir = Path(output_dir)
    
    # 예측기 초기화
    predictor = AlgaePredictor(model_path)
    
    # .SAFE 폴더 찾기
    safe_folders = sorted(sentinel_dir.glob('*.SAFE'))
    
    # 날짜 필터링
    def parse_date(folder):
        return folder.name.split('_')[2][:8]
    
    if start_date:
        safe_folders = [f for f in safe_folders if parse_date(f) >= start_date]
    if end_date:
        safe_folders = [f for f in safe_folders if parse_date(f) <= end_date]
    
    print(f"Processing {len(safe_folders)} images...")
    
    # 결과 수집
    all_stats = []
    
    for folder in safe_folders:
        try:
            result = predictor.predict(folder, output_dir=output_dir)
            all_stats.append(result['stats'])
        except Exception as e:
            print(f"Error processing {folder.name}: {e}")
            continue
    
    # 시계열 요약
    import pandas as pd
    df = pd.DataFrame(all_stats)
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')
    df.to_csv(output_dir / 'algae_timeseries.csv', index=False)
    
    # 시계열 그래프
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(df['date'], df['algae_ratio'], 'go-', linewidth=2, markersize=8)
    ax.fill_between(df['date'], 0, df['algae_ratio'], alpha=0.3, color='green')
    ax.set_xlabel('Date')
    ax.set_ylabel('Algae Coverage (%)')
    ax.set_title('Algae Bloom Time Series')
    ax.grid(True, alpha=0.3)
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(output_dir / 'algae_timeseries.png', dpi=150)
    plt.close()
    
    print(f"\nBatch prediction complete!")
    print(f"Results saved to: {output_dir}")
    
    return df


if __name__ == '__main__':
    # 설정
    SENTINEL_DIR = r'C:\project\ERO_WQ\센티넬'
    MODEL_PATH = r'C:\project\ERO_WQ\센티넬\models\best_model.pth'
    OUTPUT_DIR = r'C:\project\ERO_WQ\센티넬\predictions'
    
    # 단일 영상 예측 예시
    # predictor = AlgaePredictor(MODEL_PATH)
    # safe_folder = r'C:\project\ERO_WQ\센티넬\S2A_MSIL2A_20240811T020651_N0511_R103_T52SDE_20240811T055751.SAFE'
    # result = predictor.predict(safe_folder, output_dir=OUTPUT_DIR)
    
    # 일괄 예측 (2024년 여름)
    df = batch_predict(
        SENTINEL_DIR, 
        MODEL_PATH, 
        OUTPUT_DIR,
        start_date='20240601',
        end_date='20240930'
    )
