"""
Sentinel-2 녹조 예측용 전처리 코드
- 밴드 선택 및 리샘플링 (B3, B4, B5, B8)
- 주남저수지 영역 클리핑
- 256x256 패치 생성
- NDCI 기반 라벨 마스크 생성

작성: 2024
"""

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.mask import mask
from rasterio.warp import calculate_default_transform, reproject
from pathlib import Path
import os
from glob import glob
import json
from tqdm import tqdm
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


class Sentinel2Preprocessor:
    """Sentinel-2 영상 전처리 클래스"""
    
    def __init__(self, sentinel_dir, output_dir, 
                 patch_size=256, stride=256, 
                 ndci_threshold=0.1,
                 aoi_geojson=None):
        """
        Parameters
        ----------
        sentinel_dir : str
            Sentinel-2 .SAFE 폴더들이 있는 디렉토리
        output_dir : str
            전처리된 패치를 저장할 디렉토리
        patch_size : int
            패치 크기 (default: 256)
        stride : int
            패치 간격 (stride < patch_size면 overlapping)
        ndci_threshold : float
            녹조 판정 NDCI 임계값 (default: 0.1)
        aoi_geojson : str or dict
            관심영역(AOI) GeoJSON 파일 경로 또는 딕셔너리
        """
        self.sentinel_dir = Path(sentinel_dir)
        self.output_dir = Path(output_dir)
        self.patch_size = patch_size
        self.stride = stride
        self.ndci_threshold = ndci_threshold
        self.aoi_geojson = aoi_geojson
        
        # 출력 디렉토리 생성
        (self.output_dir / 'images').mkdir(parents=True, exist_ok=True)
        (self.output_dir / 'masks').mkdir(parents=True, exist_ok=True)
        (self.output_dir / 'full_images').mkdir(parents=True, exist_ok=True)
        
    def find_safe_folders(self):
        """모든 .SAFE 폴더 찾기"""
        safe_folders = sorted(self.sentinel_dir.glob('*.SAFE'))
        print(f"발견된 Sentinel-2 영상: {len(safe_folders)}개")
        return safe_folders
    
    def parse_date_from_folder(self, safe_folder):
        """폴더명에서 촬영일자 추출"""
        # S2A_MSIL2A_20240811T020651_... -> 20240811
        folder_name = safe_folder.name
        date_str = folder_name.split('_')[2][:8]
        return datetime.strptime(date_str, '%Y%m%d')
    
    def find_band_files(self, safe_folder):
        """
        .SAFE 폴더 내에서 필요한 밴드 파일 찾기
        
        Returns
        -------
        dict : 밴드별 파일 경로
        """
        band_files = {}
        
        # IMG_DATA 폴더 찾기
        img_data = safe_folder / 'GRANULE'
        granule_folder = list(img_data.glob('L2A_*'))[0]
        img_folder = granule_folder / 'IMG_DATA'
        
        # 10m 밴드 (B03, B04, B08)
        r10m = img_folder / 'R10m'
        band_files['B03'] = list(r10m.glob('*_B03_10m.jp2'))[0]
        band_files['B04'] = list(r10m.glob('*_B04_10m.jp2'))[0]
        band_files['B08'] = list(r10m.glob('*_B08_10m.jp2'))[0]
        
        # 20m 밴드 (B05, SCL)
        r20m = img_folder / 'R20m'
        band_files['B05'] = list(r20m.glob('*_B05_20m.jp2'))[0]
        band_files['SCL'] = list(r20m.glob('*_SCL_20m.jp2'))[0]
        
        return band_files
    
    def load_band(self, filepath):
        """밴드 파일 로드"""
        with rasterio.open(filepath) as src:
            data = src.read(1).astype(np.float32)
            profile = src.profile.copy()
            transform = src.transform
            crs = src.crs
            bounds = src.bounds
        return data, profile, transform, crs, bounds
    
    def resample_to_10m(self, data_20m, profile_20m, profile_10m):
        """
        20m 해상도 밴드를 10m로 리샘플링
        
        Parameters
        ----------
        data_20m : numpy array
            20m 해상도 데이터
        profile_20m : dict
            20m 데이터의 rasterio profile
        profile_10m : dict
            목표 10m 데이터의 rasterio profile
            
        Returns
        -------
        numpy array : 10m로 리샘플링된 데이터
        """
        # 출력 배열 생성 (10m 크기)
        dst_shape = (profile_10m['height'], profile_10m['width'])
        data_10m = np.empty(dst_shape, dtype=np.float32)
        
        # 리샘플링 수행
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
    
    def create_water_mask(self, scl_data):
        """
        SCL(Scene Classification)에서 물 마스크 생성
        
        SCL 값:
        - 6: Water
        - 3: Cloud shadows (제외)
        - 8, 9: Cloud medium/high probability (제외)
        - 10: Thin cirrus (제외)
        
        Returns
        -------
        numpy array : 물 영역 마스크 (1: 물, 0: 비물)
        """
        water_mask = (scl_data == 6).astype(np.uint8)
        
        # 구름/그림자 마스크 (제외할 영역)
        cloud_mask = np.isin(scl_data, [3, 8, 9, 10])
        
        return water_mask, cloud_mask
    
    def calculate_ndci(self, red_edge, red):
        """
        NDCI (Normalized Difference Chlorophyll Index) 계산
        NDCI = (Red Edge - Red) / (Red Edge + Red)
        
        Parameters
        ----------
        red_edge : numpy array
            B05 밴드 (Red Edge, 705nm)
        red : numpy array
            B04 밴드 (Red, 665nm)
            
        Returns
        -------
        numpy array : NDCI 값 (-1 ~ 1)
        """
        # 0으로 나누기 방지
        denominator = red_edge + red
        denominator[denominator == 0] = 1e-10
        
        ndci = (red_edge - red) / denominator
        
        # 이상치 클리핑
        ndci = np.clip(ndci, -1, 1)
        
        return ndci
    
    def create_algae_mask(self, ndci, water_mask, cloud_mask):
        """
        녹조 마스크 생성
        
        Parameters
        ----------
        ndci : numpy array
            NDCI 값
        water_mask : numpy array
            물 영역 마스크
        cloud_mask : numpy array
            구름/그림자 마스크
            
        Returns
        -------
        numpy array : 녹조 마스크 (1: 녹조, 0: 비녹조, 255: 무효)
        """
        # 녹조 판정: NDCI > threshold AND 물 영역
        algae_mask = np.zeros_like(ndci, dtype=np.uint8)
        algae_mask[(ndci > self.ndci_threshold) & (water_mask == 1)] = 1
        
        # 구름/그림자 영역은 무효(255)로 표시
        algae_mask[cloud_mask] = 255
        
        return algae_mask
    
    def normalize_band(self, data):
        """
        밴드 데이터 정규화 (0~1)
        Sentinel-2 L2A 반사도 값은 보통 0~10000
        """
        return np.clip(data / 10000.0, 0, 1)
    
    def process_single_image(self, safe_folder, save_full=True):
        """
        단일 Sentinel-2 영상 처리
        
        Parameters
        ----------
        safe_folder : Path
            .SAFE 폴더 경로
        save_full : bool
            전체 이미지 저장 여부
            
        Returns
        -------
        dict : 처리 결과 정보
        """
        date = self.parse_date_from_folder(safe_folder)
        date_str = date.strftime('%Y%m%d')
        print(f"\n처리 중: {safe_folder.name} ({date_str})")
        
        # 밴드 파일 찾기
        try:
            band_files = self.find_band_files(safe_folder)
        except Exception as e:
            print(f"  오류: 밴드 파일을 찾을 수 없음 - {e}")
            return None
        
        # 10m 밴드 로드
        print("  밴드 로딩...")
        b03, profile_10m, transform_10m, crs, bounds = self.load_band(band_files['B03'])
        b04, _, _, _, _ = self.load_band(band_files['B04'])
        b08, _, _, _, _ = self.load_band(band_files['B08'])
        
        # 20m 밴드 로드 및 리샘플링
        b05_20m, profile_20m, _, _, _ = self.load_band(band_files['B05'])
        scl_20m, scl_profile, _, _, _ = self.load_band(band_files['SCL'])
        
        print("  B05 리샘플링 (20m → 10m)...")
        b05 = self.resample_to_10m(b05_20m, profile_20m, profile_10m)
        
        print("  SCL 리샘플링 (20m → 10m)...")
        scl = self.resample_to_10m(scl_20m, scl_profile, profile_10m)
        scl = np.round(scl).astype(np.uint8)  # SCL은 정수값
        
        # 마스크 생성
        print("  마스크 생성...")
        water_mask, cloud_mask = self.create_water_mask(scl)
        
        # NDCI 계산
        print("  NDCI 계산...")
        ndci = self.calculate_ndci(b05, b04)
        
        # 녹조 마스크 생성
        algae_mask = self.create_algae_mask(ndci, water_mask, cloud_mask)
        
        # 밴드 정규화
        print("  밴드 정규화...")
        b03_norm = self.normalize_band(b03)
        b04_norm = self.normalize_band(b04)
        b05_norm = self.normalize_band(b05)
        b08_norm = self.normalize_band(b08)
        
        # 4채널 스택 생성 (B03, B04, B05, B08)
        stacked = np.stack([b03_norm, b04_norm, b05_norm, b08_norm], axis=0)
        
        # 전체 이미지 저장
        if save_full:
            print("  전체 이미지 저장...")
            full_profile = profile_10m.copy()
            full_profile.update(count=4, dtype='float32')
            
            full_img_path = self.output_dir / 'full_images' / f'{date_str}_4bands.tif'
            with rasterio.open(full_img_path, 'w', **full_profile) as dst:
                dst.write(stacked)
            
            # NDCI 저장
            ndci_profile = profile_10m.copy()
            ndci_profile.update(count=1, dtype='float32')
            ndci_path = self.output_dir / 'full_images' / f'{date_str}_ndci.tif'
            with rasterio.open(ndci_path, 'w', **ndci_profile) as dst:
                dst.write(ndci, 1)
            
            # 녹조 마스크 저장
            mask_profile = profile_10m.copy()
            mask_profile.update(count=1, dtype='uint8')
            mask_path = self.output_dir / 'full_images' / f'{date_str}_algae_mask.tif'
            with rasterio.open(mask_path, 'w', **mask_profile) as dst:
                dst.write(algae_mask, 1)
        
        # 패치 생성
        print("  패치 생성...")
        n_patches = self.create_patches(stacked, algae_mask, date_str, water_mask)
        
        result = {
            'date': date_str,
            'folder': safe_folder.name,
            'shape': stacked.shape,
            'n_patches': n_patches,
            'water_pixels': int(water_mask.sum()),
            'algae_pixels': int((algae_mask == 1).sum()),
            'cloud_pixels': int(cloud_mask.sum())
        }
        
        print(f"  완료: {n_patches}개 패치 생성")
        print(f"  물 픽셀: {result['water_pixels']:,}, 녹조 픽셀: {result['algae_pixels']:,}")
        
        return result
    
    def create_patches(self, stacked, mask, date_str, water_mask):
        """
        패치 생성 및 저장
        
        Parameters
        ----------
        stacked : numpy array
            (4, H, W) 형태의 스택 이미지
        mask : numpy array
            (H, W) 형태의 녹조 마스크
        date_str : str
            날짜 문자열
        water_mask : numpy array
            물 영역 마스크 (물이 포함된 패치만 저장)
            
        Returns
        -------
        int : 생성된 패치 수
        """
        _, h, w = stacked.shape
        patch_count = 0
        
        for y in range(0, h - self.patch_size + 1, self.stride):
            for x in range(0, w - self.patch_size + 1, self.stride):
                # 패치 추출
                img_patch = stacked[:, y:y+self.patch_size, x:x+self.patch_size]
                mask_patch = mask[y:y+self.patch_size, x:x+self.patch_size]
                water_patch = water_mask[y:y+self.patch_size, x:x+self.patch_size]
                
                # 물 영역이 10% 이상인 패치만 저장
                water_ratio = water_patch.sum() / (self.patch_size * self.patch_size)
                if water_ratio < 0.1:
                    continue
                
                # 무효 픽셀(255)이 50% 이상이면 스킵
                invalid_ratio = (mask_patch == 255).sum() / (self.patch_size * self.patch_size)
                if invalid_ratio > 0.5:
                    continue
                
                # 저장
                patch_name = f'{date_str}_{y:05d}_{x:05d}'
                
                # 이미지 패치 저장 (.npy)
                np.save(self.output_dir / 'images' / f'{patch_name}.npy', img_patch)
                
                # 마스크 패치 저장 (.npy)
                np.save(self.output_dir / 'masks' / f'{patch_name}.npy', mask_patch)
                
                patch_count += 1
        
        return patch_count
    
    def process_all(self, start_date=None, end_date=None):
        """
        모든 Sentinel-2 영상 처리
        
        Parameters
        ----------
        start_date : str
            시작 날짜 (YYYYMMDD)
        end_date : str
            종료 날짜 (YYYYMMDD)
        """
        safe_folders = self.find_safe_folders()
        
        # 날짜 필터링
        if start_date:
            start = datetime.strptime(start_date, '%Y%m%d')
            safe_folders = [f for f in safe_folders if self.parse_date_from_folder(f) >= start]
        if end_date:
            end = datetime.strptime(end_date, '%Y%m%d')
            safe_folders = [f for f in safe_folders if self.parse_date_from_folder(f) <= end]
        
        print(f"\n처리할 영상: {len(safe_folders)}개")
        print("=" * 60)
        
        results = []
        for folder in tqdm(safe_folders, desc="전체 진행"):
            result = self.process_single_image(folder)
            if result:
                results.append(result)
        
        # 결과 요약 저장
        summary = {
            'total_images': len(results),
            'total_patches': sum(r['n_patches'] for r in results),
            'patch_size': self.patch_size,
            'stride': self.stride,
            'ndci_threshold': self.ndci_threshold,
            'results': results
        }
        
        with open(self.output_dir / 'preprocessing_summary.json', 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        
        print("\n" + "=" * 60)
        print(f"처리 완료!")
        print(f"  총 영상: {summary['total_images']}개")
        print(f"  총 패치: {summary['total_patches']}개")
        print(f"  결과 저장: {self.output_dir}")
        
        return summary


def create_junam_aoi():
    """
    주남저수지 영역 GeoJSON 생성 (대략적인 범위)
    실제 사용시 정확한 경계 shapefile 사용 권장
    """
    # 주남저수지 대략적 좌표 (WGS84)
    # 중심: 35.3°N, 128.7°E 근처
    aoi = {
        "type": "Polygon",
        "coordinates": [[
            [128.65, 35.28],
            [128.75, 35.28],
            [128.75, 35.35],
            [128.65, 35.35],
            [128.65, 35.28]
        ]]
    }
    return aoi


if __name__ == '__main__':
    # 설정
    SENTINEL_DIR = r'C:\project\ERO_WQ\센티넬'
    OUTPUT_DIR = r'C:\project\ERO_WQ\센티넬\preprocessed'
    
    # 전처리 객체 생성
    preprocessor = Sentinel2Preprocessor(
        sentinel_dir=SENTINEL_DIR,
        output_dir=OUTPUT_DIR,
        patch_size=256,
        stride=256,  # 겹치지 않게
        ndci_threshold=0.1
    )
    
    # 2024년 여름 데이터만 처리 (녹조 시즌)
    # summary = preprocessor.process_all(start_date='20240601', end_date='20240930')
    
    # 모든 데이터 처리
    summary = preprocessor.process_all()
