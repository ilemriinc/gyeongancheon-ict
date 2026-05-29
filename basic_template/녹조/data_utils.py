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

class SentinelLoader:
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
        
        with rasterio.open(band_files['B03']) as src:
            water_body_reproj = self.water_body_gdf.to_crs(src.crs)
            shapes = list(water_body_reproj.geometry)
            b03, transform = mask(src, shapes, crop=True, filled=True, nodata=0)
            profile = src.profile.copy()
            profile.update(height=b03.shape[1], width=b03.shape[2], transform=transform)
            crs = src.crs
        
        b03 = b03[0].astype(np.float32)
        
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
            
        target_shape = (profile['height'], profile['width'])
        b05 = np.empty(target_shape, dtype=np.float32)
        reproject(b05_20m, b05, src_transform=transform_20m, src_crs=crs, dst_transform=transform, dst_crs=crs, resampling=Resampling.bilinear)
        
        # 정규화
        b02 = np.clip(b02 / 10000.0, 0, 1)
        b03 = np.clip(b03 / 10000.0, 0, 1)
        b04 = np.clip(b04 / 10000.0, 0, 1)
        b05 = np.clip(b05 / 10000.0, 0, 1)
        b08 = np.clip(b08 / 10000.0, 0, 1)
        
        eps = 1e-10
        ndci = (b05 - b04) / (b05 + b04 + eps)
        ndvi = (b08 - b04) / (b08 + b04 + eps)
        ndwi = (b03 - b08) / (b03 + b08 + eps)
        
        valid_mask = (b03 > 0.01) & (b04 > 0.01)
        
        # [중요 수정] 녹조 라벨링 기준 절대화
        # 기존: threshold = np.mean(valid_ndci) + 0.5 * np.std(valid_ndci) (상대평가)
        # 변경: threshold = 0.15 (절대평가, 확실한 녹조만 학습)
        threshold = 0.15
        
        if valid_mask.sum() > 100:
            algae_mask = (ndci > threshold) & valid_mask
        else:
            algae_mask = np.zeros_like(valid_mask)
            
        h, w = self.target_size
        def safe_resize(arr, target):
            return resize(arr, target, mode='reflect', anti_aliasing=True, preserve_range=True)
        
        features = np.stack([
            safe_resize(b02, (h, w)), safe_resize(b03, (h, w)), safe_resize(b04, (h, w)), safe_resize(b05, (h, w)),
            safe_resize(b08, (h, w)), safe_resize(ndci, (h, w)), safe_resize(ndvi, (h, w)), safe_resize(ndwi, (h, w)),
        ], axis=0).astype(np.float32)
        
        mask_resized = safe_resize(valid_mask.astype(np.float32), (h, w))
        mask_resized = (mask_resized > 0.5).astype(np.float32)
        label = safe_resize(algae_mask.astype(np.float32), (h, w))
        
        rgb = np.stack([safe_resize(b04, (h, w)), safe_resize(b03, (h, w)), safe_resize(b02, (h, w))], axis=-1)
        rgb = np.clip(rgb * 3, 0, 1)
        
        algae_ratio = algae_mask.sum() / max(valid_mask.sum(), 1) * 100
        ndci_mean = ndci[valid_mask].mean() if valid_mask.sum() > 0 else 0
        ndci_resized = safe_resize(ndci, (h, w))
        
        return {
            'features': features, 'mask': mask_resized, 'label': label,
            'rgb': rgb, 'algae_ratio': algae_ratio, 'ndci_mean': ndci_mean, 'ndci_map': ndci_resized
        }

class WeatherProcessor:
    def __init__(self, weather_file):
        if not Path(weather_file).exists():
            self.daily = None
            return
        self.df = pd.read_excel(weather_file)
        self.df['일시'] = pd.to_datetime(self.df['일시'])
        self.df['date'] = self.df['일시'].dt.date
        self.daily = self.df.groupby('date').agg({
            '기온(°C)': ['mean', 'max', 'min'], '강수량(mm)': 'sum',
            '풍속(m/s)': 'mean', '습도(%)': 'mean', '일사(MJ/m2)': 'sum'
        }).round(3)
        self.daily.columns = ['temp_mean', 'temp_max', 'temp_min', 'precip', 'wind', 'humidity', 'solar']
        self.daily = self.daily.reset_index()
        self.daily['date'] = pd.to_datetime(self.daily['date'])
        for col in self.daily.columns[1:]:
            self.daily[col] = self.daily[col].interpolate().fillna(method='bfill').fillna(method='ffill')
        feature_cols = self.daily.columns[1:]
        self.stats = {}
        for col in feature_cols:
            mean, std = self.daily[col].mean(), self.daily[col].std()
            self.daily[col] = (self.daily[col] - mean) / (std + 1e-6)
            self.stats[col] = (mean, std)

    def get_weather_sequence(self, target_date, seq_len=14):
        if self.daily is None: return np.zeros((seq_len, 7), dtype=np.float32)
        target_date = pd.to_datetime(target_date)
        end_idx = self.daily[self.daily['date'] == target_date].index
        if len(end_idx) == 0: return np.zeros((seq_len, 7), dtype=np.float32)
        idx = end_idx[0]
        if idx < seq_len - 1:
            pad_len = seq_len - 1 - idx
            data = self.daily.iloc[:idx+1, 1:].values
            padding = np.tile(data[0], (pad_len, 1))
            seq = np.vstack([padding, data])
        else:
            seq = self.daily.iloc[idx-seq_len+1:idx+1, 1:].values
        return seq.astype(np.float32)

class AlgaeDataset(Dataset):
    def __init__(self, data_list, augment=False):
        self.data_list = data_list
        self.augment = augment
    
    def __len__(self):
        return len(self.data_list)
    
    def __getitem__(self, idx):
        data = self.data_list[idx]
        
        features = torch.from_numpy(data['features']).float()
        label = torch.from_numpy(data['label']).float()
        mask = torch.from_numpy(data['mask']).float()
        weather = torch.from_numpy(data['weather_seq']).float()
        weight = torch.tensor(data['weight']).float()
        
        # 증강을 위한 차원 확장 (H,W) -> (1,H,W)
        label = label.unsqueeze(0)
        mask = mask.unsqueeze(0)
        
        if self.augment:
            if random.random() > 0.5:
                features = torch.flip(features, [2])
                label = torch.flip(label, [2])
                mask = torch.flip(mask, [2])
            if random.random() > 0.5:
                features = torch.flip(features, [1])
                label = torch.flip(label, [1])
                mask = torch.flip(mask, [1])
            k = random.randint(0, 3)
            if k > 0:
                features = torch.rot90(features, k, [1, 2])
                label = torch.rot90(label, k, [1, 2])
                mask = torch.rot90(mask, k, [1, 2])
        
        # 차원 복구 (H,W)
        label = label.squeeze(0)
        mask = mask.squeeze(0)
        
        return features, weather, label, mask, weight