import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.mask import mask
from rasterio.enums import Resampling
from rasterio.warp import reproject
from skimage.transform import resize
from pathlib import Path
import torch
from torch.utils.data import Dataset
import random
import warnings

warnings.filterwarnings('ignore')

# ============================================================
# Chl-a 변환 함수 (식 3)
# ============================================================
def ndci_to_chla(ndci):
    """
    NDCI → Chl-a 농도 변환
    
    수식: Chl-a = 14.039 + 86.115×NDCI + 194.325×NDCI²
    
    Args:
        ndci: NDCI 값 (스칼라 또는 numpy array)
    
    Returns:
        Chl-a 농도 (μg/L)
    """
    chla = 14.039 + 86.115 * ndci + 194.325 * ndci**2
    return np.maximum(chla, 0)  # 음수 방지


def chla_to_ndci(chla):
    """
    Chl-a 농도 → NDCI 역변환
    
    Args:
        chla: Chl-a 농도 (μg/L)
    
    Returns:
        NDCI 값
    """
    a = 194.325
    b = 86.115
    c = 14.039 - chla
    discriminant = b**2 - 4*a*c
    
    if isinstance(discriminant, (int, float)):
        if discriminant < 0:
            return 0
        return (-b + discriminant**0.5) / (2*a)
    else:
        discriminant = np.maximum(discriminant, 0)
        return (-b + np.sqrt(discriminant)) / (2*a)


# 녹조 경보 기준 NDCI 임계값
NDCI_THRESHOLD_CONCERN = chla_to_ndci(15)    # 관심: Chl-a 15 μg/L
NDCI_THRESHOLD_WARNING = chla_to_ndci(25)    # 경계: Chl-a 25 μg/L
NDCI_THRESHOLD_OUTBREAK = chla_to_ndci(100)  # 대발생: Chl-a 100 μg/L


class SentinelLoader:
    """
    Sentinel-2 위성영상 로더
    
    [Version 2.0] Chl-a 농도 라벨링
    - 기존: NDCI > 0.15 (고정 임계값)
    - 변경: NDCI → Chl-a 변환 후 농도값을 라벨로 사용
    """
    def __init__(self, water_body_shp, target_size=(128, 128)):
        self.target_size = target_size
        self.water_body_gdf = gpd.read_file(water_body_shp)
    
    def load(self, safe_folder):
        safe_folder = Path(safe_folder)
        if (safe_folder / safe_folder.name).exists():
            safe_folder = safe_folder / safe_folder.name
            
        granule = list((safe_folder / 'GRANULE').glob('L2A_*'))[0]
        img_folder = granule / 'IMG_DATA'
        r10m = img_folder / 'R10m'
        r20m = img_folder / 'R20m'
        
        band_files = {
            'B02': list(r10m.glob('*_B02_10m.jp2'))[0],
            'B03': list(r10m.glob('*_B03_10m.jp2'))[0],
            'B04': list(r10m.glob('*_B04_10m.jp2'))[0],
            'B05': list(r20m.glob('*_B05_20m.jp2'))[0],
            'B08': list(r10m.glob('*_B08_10m.jp2'))[0],
        }
        
        # B03 기준으로 마스킹
        with rasterio.open(band_files['B03']) as src:
            water_body_reproj = self.water_body_gdf.to_crs(src.crs)
            shapes = list(water_body_reproj.geometry)
            b03, transform = mask(src, shapes, crop=True, filled=True, nodata=0)
            profile = src.profile.copy()
            profile.update(height=b03.shape[1], width=b03.shape[2], transform=transform)
            crs = src.crs
        
        b03 = b03[0].astype(np.float32)
        
        # 나머지 밴드 로드
        with rasterio.open(band_files['B02']) as src:
            b02, _ = mask(src, shapes, crop=True, filled=True, nodata=0)
            b02 = b02[0].astype(np.float32)
        with rasterio.open(band_files['B04']) as src:
            b04, _ = mask(src, shapes, crop=True, filled=True, nodata=0)
            b04 = b04[0].astype(np.float32)
        with rasterio.open(band_files['B08']) as src:
            b08, _ = mask(src, shapes, crop=True, filled=True, nodata=0)
            b08 = b08[0].astype(np.float32)
        with rasterio.open(band_files['B05']) as src:
            water_body_20m = self.water_body_gdf.to_crs(src.crs)
            b05_20m, transform_20m = mask(src, list(water_body_20m.geometry), crop=True, filled=True, nodata=0)
            b05_20m = b05_20m[0].astype(np.float32)
            
        # B05 리샘플링 (20m → 10m)
        target_shape = (profile['height'], profile['width'])
        b05 = np.empty(target_shape, dtype=np.float32)
        reproject(b05_20m, b05, src_transform=transform_20m, src_crs=crs, 
                  dst_transform=transform, dst_crs=crs, resampling=Resampling.bilinear)
        
        # 정규화 (0-1)
        b02 = np.clip(b02 / 10000.0, 0, 1)
        b03 = np.clip(b03 / 10000.0, 0, 1)
        b04 = np.clip(b04 / 10000.0, 0, 1)
        b05 = np.clip(b05 / 10000.0, 0, 1)
        b08 = np.clip(b08 / 10000.0, 0, 1)
        
        # 지수 계산
        eps = 1e-10
        ndci = (b05 - b04) / (b05 + b04 + eps)
        ndvi = (b08 - b04) / (b08 + b04 + eps)
        ndwi = (b03 - b08) / (b03 + b08 + eps)
        
        # 유효 마스크
        valid_mask = (b03 > 0.01) & (b04 > 0.01)
        
        # ============================================================
        # [핵심 수정] Chl-a 농도 라벨 생성
        # ============================================================
        # NDCI → Chl-a 변환
        chla_map = ndci_to_chla(ndci)
        
        # 유효하지 않은 영역은 0으로 설정
        chla_map = chla_map * valid_mask
        
        # 녹조 이진 마스크 (경계 기준: Chl-a >= 25 μg/L)
        algae_mask = (chla_map >= 25) & valid_mask
        
        # 리사이즈
        h, w = self.target_size
        def safe_resize(arr, target):
            return resize(arr, target, mode='reflect', anti_aliasing=True, preserve_range=True)
        
        # 8채널 특성 스택
        features = np.stack([
            safe_resize(b02, (h, w)), 
            safe_resize(b03, (h, w)), 
            safe_resize(b04, (h, w)), 
            safe_resize(b05, (h, w)),
            safe_resize(b08, (h, w)), 
            safe_resize(ndci, (h, w)), 
            safe_resize(ndvi, (h, w)), 
            safe_resize(ndwi, (h, w)),
        ], axis=0).astype(np.float32)
        
        mask_resized = safe_resize(valid_mask.astype(np.float32), (h, w))
        mask_resized = (mask_resized > 0.5).astype(np.float32)
        
        # [수정] 라벨: Chl-a 농도 (회귀용)
        chla_resized = safe_resize(chla_map, (h, w)).astype(np.float32)
        
        # 이진 라벨 (분류 평가용)
        label_binary = safe_resize(algae_mask.astype(np.float32), (h, w))
        
        # RGB 시각화용
        rgb = np.stack([
            safe_resize(b04, (h, w)), 
            safe_resize(b03, (h, w)), 
            safe_resize(b02, (h, w))
        ], axis=-1)
        rgb = np.clip(rgb * 3, 0, 1)
        
        # 통계 계산
        valid_chla = chla_map[valid_mask]
        chla_mean = valid_chla.mean() if len(valid_chla) > 0 else 0
        chla_max = valid_chla.max() if len(valid_chla) > 0 else 0
        
        algae_ratio = algae_mask.sum() / max(valid_mask.sum(), 1) * 100
        ndci_mean = ndci[valid_mask].mean() if valid_mask.sum() > 0 else 0
        ndci_resized = safe_resize(ndci, (h, w))
        
        return {
            'features': features,
            'mask': mask_resized,
            'label': chla_resized,           # [수정] Chl-a 농도 (회귀용)
            'label_binary': label_binary,    # [추가] 이진 라벨 (평가용)
            'rgb': rgb,
            'algae_ratio': algae_ratio,
            'ndci_mean': ndci_mean,
            'ndci_map': ndci_resized,
            'chla_map': safe_resize(chla_map, (h, w)),  # [추가] Chl-a 맵
            'chla_mean': chla_mean,          # [추가] 평균 Chl-a
            'chla_max': chla_max,            # [추가] 최대 Chl-a
        }


class WeatherProcessor:
    """
    기상 데이터 처리기
    
    창원기상대 데이터를 읽어서 LSTM 입력용 시퀀스 생성
    """
    def __init__(self, weather_file):
        if not Path(weather_file).exists():
            self.daily = None
            self.stats = {}
            return
            
        self.df = pd.read_excel(weather_file)
        self.df['일시'] = pd.to_datetime(self.df['일시'])
        self.df['date'] = self.df['일시'].dt.date
        
        # 일별 집계
        self.daily = self.df.groupby('date').agg({
            '기온(°C)': ['mean', 'max', 'min'], 
            '강수량(mm)': 'sum',
            '풍속(m/s)': 'mean', 
            '습도(%)': 'mean', 
            '일사(MJ/m2)': 'sum'
        }).round(3)
        
        self.daily.columns = ['temp_mean', 'temp_max', 'temp_min', 'precip', 'wind', 'humidity', 'solar']
        self.daily = self.daily.reset_index()
        self.daily['date'] = pd.to_datetime(self.daily['date'])
        
        # 결측치 보간
        for col in self.daily.columns[1:]:
            self.daily[col] = self.daily[col].interpolate().fillna(method='bfill').fillna(method='ffill')
        
        # 정규화 (Z-score) 및 통계 저장
        feature_cols = self.daily.columns[1:]
        self.stats = {}
        self.daily_raw = self.daily.copy()  # 원본 저장
        
        for col in feature_cols:
            mean, std = self.daily[col].mean(), self.daily[col].std()
            self.daily[col] = (self.daily[col] - mean) / (std + 1e-6)
            self.stats[col] = (mean, std)

    def get_weather_sequence(self, target_date, seq_len=14):
        """
        LSTM용 기상 시퀀스 생성 (seq_len일치)
        """
        if self.daily is None:
            return np.zeros((seq_len, 7), dtype=np.float32)
            
        target_date = pd.to_datetime(target_date)
        end_idx = self.daily[self.daily['date'] == target_date].index
        
        if len(end_idx) == 0:
            return np.zeros((seq_len, 7), dtype=np.float32)
            
        idx = end_idx[0]
        
        if idx < seq_len - 1:
            pad_len = seq_len - 1 - idx
            data = self.daily.iloc[:idx+1, 1:].values
            padding = np.tile(data[0], (pad_len, 1))
            seq = np.vstack([padding, data])
        else:
            seq = self.daily.iloc[idx-seq_len+1:idx+1, 1:].values
            
        return seq.astype(np.float32)
    
    def get_raw_weather(self, target_date):
        """
        특정 날짜의 원본 기상 데이터 반환 (시각화용)
        """
        if self.daily_raw is None:
            return {}
            
        target_date = pd.to_datetime(target_date)
        row = self.daily_raw[self.daily_raw['date'] == target_date]
        
        if row.empty:
            return {}
            
        return {
            'temp_mean': row['temp_mean'].values[0],
            'temp_max': row['temp_max'].values[0],
            'temp_min': row['temp_min'].values[0],
            'precip': row['precip'].values[0],
            'wind': row['wind'].values[0],
            'humidity': row['humidity'].values[0],
            'solar': row['solar'].values[0],
        }


class AlgaeDataset(Dataset):
    """
    녹조 예측 데이터셋
    
    [Version 2.0] Chl-a 농도 회귀용
    - label: Chl-a 농도 (μg/L)
    """
    def __init__(self, data_list, augment=False):
        self.data_list = data_list
        self.augment = augment
    
    def __len__(self):
        return len(self.data_list)
    
    def __getitem__(self, idx):
        data = self.data_list[idx]
        
        features = torch.from_numpy(data['features']).float()
        label = torch.from_numpy(data['label']).float()  # Chl-a 농도
        mask = torch.from_numpy(data['mask']).float()
        weather = torch.from_numpy(data['weather_seq']).float()
        weight = torch.tensor(data['weight']).float()
        
        # 증강을 위한 차원 확장 (H,W) -> (1,H,W)
        label = label.unsqueeze(0)
        mask = mask.unsqueeze(0)
        
        if self.augment:
            # 좌우 반전
            if random.random() > 0.5:
                features = torch.flip(features, [2])
                label = torch.flip(label, [2])
                mask = torch.flip(mask, [2])
            # 상하 반전
            if random.random() > 0.5:
                features = torch.flip(features, [1])
                label = torch.flip(label, [1])
                mask = torch.flip(mask, [1])
            # 회전
            k = random.randint(0, 3)
            if k > 0:
                features = torch.rot90(features, k, [1, 2])
                label = torch.rot90(label, k, [1, 2])
                mask = torch.rot90(mask, k, [1, 2])
        
        # 차원 복구 (H,W)
        label = label.squeeze(0)
        mask = mask.squeeze(0)
        
        return features, weather, label, mask, weight


# ============================================================
# 유틸리티 함수
# ============================================================
def get_alert_level(chla):
    """
    환경부 녹조 경보 단계 판정
    
    Args:
        chla: Chl-a 농도 (μg/L)
    
    Returns:
        (단계명, 이모지, 색상코드)
    """
    if chla >= 100:
        return ("대발생", "🔴", "#D32F2F")
    elif chla >= 25:
        return ("경계", "🟠", "#FF9800")
    elif chla >= 15:
        return ("관심", "🟡", "#FFEB3B")
    else:
        return ("정상", "🟢", "#4CAF50")


def get_alert_level_array(chla_array):
    """
    배열 전체에 대한 경보 단계 판정
    
    Returns:
        경보 단계 배열 (0: 정상, 1: 관심, 2: 경계, 3: 대발생)
    """
    levels = np.zeros_like(chla_array, dtype=np.int32)
    levels[chla_array >= 15] = 1   # 관심
    levels[chla_array >= 25] = 2   # 경계
    levels[chla_array >= 100] = 3  # 대발생
    return levels
