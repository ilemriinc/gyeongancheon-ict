import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from torch.cuda.amp import autocast, GradScaler
from pathlib import Path
from datetime import datetime
import time
import numpy as np
import matplotlib.pyplot as plt

# 모듈 Import
from model import AlgaeNet
from data_utils import SentinelLoader, WeatherProcessor, AlgaeDataset

# ============================================================
# 경로 설정 (원본 코드 경로 반영)
# ============================================================
BASE_DIR = Path(r'C:\project\ERO_WQ\녹조')
SENTINEL_DIR = BASE_DIR / '위성자료' / '센티넬'
WATER_BODY_SHP = BASE_DIR / '주남저수지유역' / '주남저수지_호내.shp'
WEATHER_FILE = BASE_DIR / '창원기상대' / '155.xlsx'
OUTPUT_DIR = BASE_DIR / 'GPU_예측결과_LSTM' # 폴더명 구분
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR = OUTPUT_DIR / 'models'
MODEL_DIR.mkdir(exist_ok=True)

# ============================================================
# 유틸리티 클래스 및 함수
# ============================================================
class AlgaeEventManager:
    def __init__(self):
        self.algae_events = [
            {'start': '2018-06-01', 'end': '2018-09-30', 'weight': 2.0},
            {'start': '2023-06-01', 'end': '2023-09-30', 'weight': 2.0},
            {'start': '2024-06-20', 'end': '2024-07-10', 'weight': 1.5},
            {'start': '2025-06-05', 'end': '2025-06-15', 'weight': 1.5},
        ]
        for event in self.algae_events:
            event['start_date'] = datetime.strptime(event['start'], '%Y-%m-%d')
            event['end_date'] = datetime.strptime(event['end'], '%Y-%m-%d')
    
    def get_weight(self, date):
        for event in self.algae_events:
            if event['start_date'] <= date <= event['end_date']:
                return event['weight']
        return 1.0

def focal_loss(logits, target, mask, gamma=2.0, alpha=0.25):
    bce = F.binary_cross_entropy_with_logits(logits, target, reduction='none')
    pred = torch.sigmoid(logits)
    pt = torch.where(target == 1, pred, 1 - pred)
    focal_weight = alpha * (1 - pt) ** gamma
    loss = focal_weight * bce
    return (loss * mask).sum() / (mask.sum() + 1e-6)

def dice_loss(logits, target, mask):
    pred = torch.sigmoid(logits) * mask
    target = target * mask
    intersection = (pred * target).sum()
    union = pred.sum() + target.sum()
    return 1 - (2 * intersection + 1) / (union + 1)

# ============================================================
# 메인 학습 함수
# ============================================================
def train():
    print("=" * 70)
    print("주남저수지 녹조 예측 - CNN+LSTM 하이브리드 모델 학습")
    print("=" * 70)

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")
    
    # 프로세서 초기화
    sentinel_loader = SentinelLoader(WATER_BODY_SHP)
    weather_proc = WeatherProcessor(WEATHER_FILE)
    event_manager = AlgaeEventManager()
    
    # 데이터 로드
    all_data = []
    folders = sorted(SENTINEL_DIR.glob('S2*_MSIL2A_*.SAFE'))
    print(f"\n총 {len(folders)}개 위성 폴더 발견. 로딩 시작...")
    
    for i, folder in enumerate(folders):
        try:
            date_str = folder.name.split('_')[2][:8]
            date = datetime.strptime(date_str, '%Y%m%d')
            
            # 1. 이미지 로드 (완성된 SentinelLoader 사용)
            data = sentinel_loader.load(folder)
            
            # 2. LSTM용 기상 시퀀스 생성 (14일치)
            data['weather_seq'] = weather_proc.get_weather_sequence(date, seq_len=14)
            data['weight'] = event_manager.get_weight(date)
            data['year'] = date.year
            data['date_str'] = date_str
            
            all_data.append(data)
            print(f"  [{i+1}/{len(folders)}] {date_str} 로드 완료")
            
        except Exception as e:
            print(f"  [ERROR] {folder.name}: {e}")
            
    # 데이터 분할 (2025년을 검증용으로 사용)
    train_data = [d for d in all_data if d['year'] <= 2024]
    val_data = [d for d in all_data if d['year'] == 2025]
    
    # 데이터 부족 시 처리
    if len(val_data) < 5:
        n_val = max(int(len(all_data) * 0.2), 5)
        train_data = all_data[:-n_val]
        val_data = all_data[-n_val:]
        
    print(f"\n학습 데이터: {len(train_data)}개, 검증 데이터: {len(val_data)}개")
    
    # 데이터셋 & 로더 (Train에는 Augmentation 적용)
    train_ds = AlgaeDataset(train_data, augment=True)
    val_ds = AlgaeDataset(val_data, augment=False)
    
    batch_size = 16 if device.type == 'cuda' else 4
    num_workers = 4 if device.type == 'cuda' else 0
    
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=num_workers, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, num_workers=num_workers, pin_memory=True)
    
    # 모델 초기화
    weather_dim = 7 # 기상 데이터 Feature 수 (temp_mean, max, min, precip, wind, hum, solar)
    model = AlgaeNet(in_channels=8, weather_dim=weather_dim, weather_seq_len=14).to(device)
    
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=100)
    scaler = GradScaler() # Mixed Precision
    
    # 학습 루프
    epochs = 100
    best_iou = 0
    history = {'train_loss': [], 'val_loss': [], 'val_iou': []}
    
    start_time = time.time()
    
    for epoch in range(epochs):
        model.train()
        train_loss = 0
        
        for features, weather, label, mask, weight in train_loader:
            features, weather = features.to(device), weather.to(device)
            label, mask, weight = label.to(device), mask.to(device), weight.to(device)
            
            optimizer.zero_grad()
            
            with autocast():
                pred = model(features, weather).squeeze(1)
                loss = (focal_loss(pred, label, mask) + dice_loss(pred, label, mask)) * weight.mean()
            
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            
            train_loss += loss.item()
            
        train_loss /= len(train_loader)
        scheduler.step()
        
        # 검증
        model.eval()
        val_loss, val_iou = 0, 0
        
        with torch.no_grad():
            for features, weather, label, mask, weight in val_loader:
                features, weather = features.to(device), weather.to(device)
                label, mask = label.to(device), mask.to(device)
                
                with autocast():
                    pred = model(features, weather).squeeze(1)
                    val_loss += (focal_loss(pred, label, mask) + dice_loss(pred, label, mask)).item()
                
                pred_prob = torch.sigmoid(pred)
                pred_bin = (pred_prob > 0.5).float()
                
                intersection = ((pred_bin * label) * mask).sum()
                union = (((pred_bin + label) > 0) * mask).sum()
                val_iou += ((intersection + 1e-6) / (union + 1e-6)).item()
        
        val_loss /= len(val_loader)
        val_iou /= len(val_loader)
        
        history['train_loss'].append(train_loss)
        history['val_loss'].append(val_loss)
        history['val_iou'].append(val_iou)
        
        if val_iou > best_iou:
            best_iou = val_iou
            torch.save(model.state_dict(), MODEL_DIR / 'best_model.pth')
            print(f"  [*] 모델 저장 (IoU: {best_iou:.4f})")
            
        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1:3d}: Loss={train_loss:.4f}/{val_loss:.4f}, IoU={val_iou:.4f}")

    # 학습 곡선 저장
    plt.figure(figsize=(10, 5))
    plt.subplot(1, 2, 1)
    plt.plot(history['train_loss'], label='Train Loss')
    plt.plot(history['val_loss'], label='Val Loss')
    plt.legend()
    plt.subplot(1, 2, 2)
    plt.plot(history['val_iou'], label='Val IoU')
    plt.savefig(OUTPUT_DIR / 'training_curves.png')
    plt.close()
    
    print(f"\n학습 완료. Best IoU: {best_iou:.4f}")

if __name__ == '__main__':
    train()