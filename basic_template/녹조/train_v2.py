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

# 모듈 Import (V2 버전)
from model_v2 import AlgaeNet, ndci_to_chla
from data_utils_v2 import SentinelLoader, WeatherProcessor, AlgaeDataset

# ============================================================
# 경로 설정
# ============================================================
BASE_DIR = Path(r'C:\project\ERO_WQ\녹조')
SENTINEL_DIR = BASE_DIR / '위성자료' / '센티넬'
WATER_BODY_SHP = BASE_DIR / '주남저수지유역' / '주남저수지_호내.shp'
WEATHER_FILE = BASE_DIR / '창원기상대' / '155.xlsx'

OUTPUT_DIR = BASE_DIR / 'GPU_예측결과_Chla_회귀'
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR = OUTPUT_DIR / 'models'
MODEL_DIR.mkdir(exist_ok=True)


# ============================================================
# 녹조 이벤트 가중치 관리
# ============================================================
class AlgaeEventManager:
    """실제 녹조 대발생 시기에 가중치 부여"""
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


# ============================================================
# [개선] 손실 함수 - 과소예측 방지
# ============================================================
def masked_mse_loss(pred, target, mask):
    """마스크가 적용된 MSE 손실"""
    diff = (pred - target) ** 2
    loss = (diff * mask).sum() / (mask.sum() + 1e-6)
    return loss


def masked_huber_loss(pred, target, mask, delta=30.0):
    """
    [수정] Huber 손실 - delta 증가로 고농도 학습 강화
    delta: 10 → 30 (고농도에서도 MSE처럼 동작)
    """
    diff = torch.abs(pred - target)
    huber = torch.where(diff < delta, 
                        0.5 * diff ** 2, 
                        delta * (diff - 0.5 * delta))
    loss = (huber * mask).sum() / (mask.sum() + 1e-6)
    return loss


def asymmetric_loss(pred, target, mask, alpha=1.5):
    """
    [추가] 비대칭 손실 함수 - 과소예측에 더 큰 패널티
    
    과소예측(pred < target): alpha배 가중치
    과대예측(pred > target): 1배 가중치
    """
    diff = pred - target
    
    # 과소예측에 더 큰 패널티
    weights = torch.where(diff < 0, alpha, 1.0)
    
    loss = weights * diff ** 2
    return (loss * mask).sum() / (mask.sum() + 1e-6)


def high_value_loss(pred, target, mask, threshold=25.0, weight=2.0):
    """
    [추가] 고농도 영역 강조 손실
    
    Chl-a >= threshold 영역에 추가 가중치
    """
    high_mask = (target >= threshold).float() * mask
    low_mask = (target < threshold).float() * mask
    
    high_loss = ((pred - target) ** 2 * high_mask).sum() / (high_mask.sum() + 1e-6)
    low_loss = ((pred - target) ** 2 * low_mask).sum() / (low_mask.sum() + 1e-6)
    
    return weight * high_loss + low_loss


def quantile_loss(pred, target, mask, quantile=0.6):
    """
    [추가] 분위수 손실 - 과소예측 보정
    
    quantile > 0.5: 과소예측에 더 민감
    """
    diff = target - pred
    loss = torch.where(diff > 0, 
                       quantile * diff,
                       (quantile - 1) * diff)
    return (torch.abs(loss) * mask).sum() / (mask.sum() + 1e-6)


# ============================================================
# 평가 지표
# ============================================================
def calculate_metrics(pred, target, mask):
    """회귀 평가 지표 계산"""
    pred_valid = pred[mask > 0.5]
    target_valid = target[mask > 0.5]
    
    if len(pred_valid) == 0:
        return {'mae': 0, 'rmse': 0, 'r2': 0, 'bias': 0}
    
    # MAE
    mae = torch.abs(pred_valid - target_valid).mean().item()
    
    # RMSE
    rmse = torch.sqrt(((pred_valid - target_valid) ** 2).mean()).item()
    
    # R²
    ss_res = ((target_valid - pred_valid) ** 2).sum()
    ss_tot = ((target_valid - target_valid.mean()) ** 2).sum()
    r2 = (1 - ss_res / (ss_tot + 1e-6)).item()
    
    # Bias (양수: 과대예측, 음수: 과소예측)
    bias = (pred_valid - target_valid).mean().item()
    
    return {'mae': mae, 'rmse': rmse, 'r2': r2, 'bias': bias}


# ============================================================
# 메인 학습 함수
# ============================================================
def train():
    print("=" * 70)
    print("주남저수지 녹조 예측 - Chl-a 회귀 모델 V2.1")
    print("[개선] 과소예측 방지: 비대칭 손실 + 고농도 강조 + Softplus 출력")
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
    
    chla_values = []  # 평균 Chl-a 수집 (바이어스 초기화용)
    
    for i, folder in enumerate(folders):
        try:
            date_str = folder.name.split('_')[2][:8]
            date = datetime.strptime(date_str, '%Y%m%d')
            
            data = sentinel_loader.load(folder)
            data['weather_seq'] = weather_proc.get_weather_sequence(date, seq_len=14)
            data['weight'] = event_manager.get_weight(date)
            data['year'] = date.year
            data['date_str'] = date_str
            
            all_data.append(data)
            chla_values.append(data['chla_mean'])
            
            if (i+1) % 20 == 0:
                print(f"  [{i+1}/{len(folders)}] 로드 중...")
            
        except Exception as e:
            print(f"  [ERROR] {folder.name}: {e}")
    
    # 평균 Chl-a 계산 (바이어스 초기화용)
    mean_chla = np.mean(chla_values)
    print(f"\n전체 데이터 평균 Chl-a: {mean_chla:.2f} μg/L (바이어스 초기화에 사용)")
            
    # 데이터 분할
    train_data = [d for d in all_data if d['year'] <= 2024]
    val_data = [d for d in all_data if d['year'] == 2025]
    
    if len(val_data) < 5:
        n_val = max(int(len(all_data) * 0.2), 5)
        train_data = all_data[:-n_val]
        val_data = all_data[-n_val:]
        
    print(f"학습: {len(train_data)}개, 검증: {len(val_data)}개")
    
    # 데이터셋 & 로더
    train_ds = AlgaeDataset(train_data, augment=True)
    val_ds = AlgaeDataset(val_data, augment=False)
    
    batch_size = 16 if device.type == 'cuda' else 4
    num_workers = 4 if device.type == 'cuda' else 0
    
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, 
                              num_workers=num_workers, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, 
                            num_workers=num_workers, pin_memory=True)
    
    # [수정] 모델 초기화 - 평균 Chl-a로 바이어스 초기화
    model = AlgaeNet(in_channels=8, weather_dim=7, init_bias=mean_chla).to(device)
    
    # [수정] 최적화 - 학습률 약간 증가
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(optimizer, T_0=20, T_mult=2)
    scaler = GradScaler()
    
    # 학습 루프
    epochs = 100
    best_mae = float('inf')
    history = {'train_loss': [], 'val_loss': [], 'val_mae': [], 'val_bias': [], 'val_r2': []}
    
    print("\n학습 시작...")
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
                
                # [핵심 수정] 복합 손실 함수 - 과소예측 방지
                loss_huber = masked_huber_loss(pred, label, mask, delta=30.0)
                loss_asym = asymmetric_loss(pred, label, mask, alpha=1.5)  # 과소예측 1.5배 패널티
                loss_high = high_value_loss(pred, label, mask, threshold=25.0, weight=2.0)  # 고농도 2배
                
                # 가중 합산
                loss = (0.3 * loss_huber + 0.4 * loss_asym + 0.3 * loss_high) * weight.mean()
            
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            
            train_loss += loss.item()
            
        train_loss /= len(train_loader)
        scheduler.step()
        
        # 검증
        model.eval()
        val_loss = 0
        val_metrics = {'mae': 0, 'rmse': 0, 'r2': 0, 'bias': 0}
        
        with torch.no_grad():
            for features, weather, label, mask, weight in val_loader:
                features, weather = features.to(device), weather.to(device)
                label, mask = label.to(device), mask.to(device)
                
                with autocast():
                    pred = model(features, weather).squeeze(1)
                    val_loss += masked_huber_loss(pred, label, mask).item()
                
                metrics = calculate_metrics(pred, label, mask)
                for k in val_metrics:
                    val_metrics[k] += metrics[k]
        
        val_loss /= len(val_loader)
        for k in val_metrics:
            val_metrics[k] /= len(val_loader)
        
        # 히스토리 저장
        history['train_loss'].append(train_loss)
        history['val_loss'].append(val_loss)
        history['val_mae'].append(val_metrics['mae'])
        history['val_bias'].append(val_metrics['bias'])
        history['val_r2'].append(val_metrics['r2'])
        
        # Best 모델 저장
        if val_metrics['mae'] < best_mae:
            best_mae = val_metrics['mae']
            torch.save(model.state_dict(), MODEL_DIR / 'best_model.pth')
            print(f"  [*] Epoch {epoch+1}: 모델 저장 (MAE: {best_mae:.2f}, Bias: {val_metrics['bias']:+.2f})")
            
        if (epoch + 1) % 10 == 0:
            bias_sign = "과소" if val_metrics['bias'] < 0 else "과대"
            print(f"Epoch {epoch+1:3d}: Loss={train_loss:.4f}/{val_loss:.4f}, "
                  f"MAE={val_metrics['mae']:.2f}, Bias={val_metrics['bias']:+.2f}({bias_sign}), R²={val_metrics['r2']:.3f}")

    # 학습 곡선 저장
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    
    axes[0, 0].plot(history['train_loss'], label='Train')
    axes[0, 0].plot(history['val_loss'], label='Val')
    axes[0, 0].set_title('Loss')
    axes[0, 0].legend()
    axes[0, 0].grid(True, alpha=0.3)
    
    axes[0, 1].plot(history['val_mae'], label='MAE', color='blue')
    axes[0, 1].set_title('MAE (ug/L)')
    axes[0, 1].legend()
    axes[0, 1].grid(True, alpha=0.3)
    
    axes[1, 0].plot(history['val_bias'], label='Bias', color='red')
    axes[1, 0].axhline(y=0, color='black', linestyle='--', alpha=0.5)
    axes[1, 0].set_title('Bias (- : Under, + : Over)')
    axes[1, 0].legend()
    axes[1, 0].grid(True, alpha=0.3)
    
    axes[1, 1].plot(history['val_r2'], label='R2', color='green')
    axes[1, 1].set_ylim(0, 1)
    axes[1, 1].set_title('R2 Score')
    axes[1, 1].legend()
    axes[1, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'training_curves.png', dpi=150)
    plt.close()
    
    elapsed = time.time() - start_time
    print(f"\n{'='*70}")
    print(f"학습 완료! 소요시간: {elapsed/60:.1f}분")
    print(f"Best MAE: {best_mae:.2f} μg/L")
    print(f"최종 Bias: {history['val_bias'][-1]:+.2f} (0에 가까울수록 좋음)")
    print(f"{'='*70}")


if __name__ == '__main__':
    train()
