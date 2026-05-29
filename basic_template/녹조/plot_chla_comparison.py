"""
시기별 Actual vs Predicted Chl-a 비교 그림 생성 (연도별 종합 포함)
"""
import torch
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from pathlib import Path
from datetime import datetime
import warnings
from collections import defaultdict

from model_v2 import AlgaeNet, ndci_to_chla
from data_utils_v2 import SentinelLoader, WeatherProcessor

warnings.filterwarnings('ignore')

# 경로 설정
BASE_DIR = Path(r'C:\project\ERO_WQ\녹조')
SENTINEL_DIR = BASE_DIR / '위성자료' / '센티넬'
WATER_BODY_SHP = BASE_DIR / '주남저수지유역' / '주남저수지_호내.shp'
WEATHER_FILE = BASE_DIR / '창원기상대' / '155.xlsx'
MODEL_DIR = BASE_DIR / 'GPU_예측결과_Chla_회귀' / 'models'
OUTPUT_DIR = BASE_DIR / 'GPU_예측결과_Chla_회귀' / '시기별_Chla_비교'
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def get_chla_cmap():
    """Chl-a 농도용 컬러맵"""
    colors = ['#FFFFFF', '#E0F7FA', '#80DEEA', '#4DD0E1', '#26C6DA',
              '#FFEB3B', '#FFC107', '#FF9800', '#F44336', '#B71C1C']
    return LinearSegmentedColormap.from_list('chla', colors)


def plot_chla_comparison_single(actual, pred, mask, date_str, save_path, stats=None):
    """개별 날짜 Actual vs Predicted 비교"""
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    
    cmap = get_chla_cmap()
    vmin, vmax = 0, 100
    
    actual_masked = np.ma.masked_where(mask < 0.5, actual)
    pred_masked = np.ma.masked_where(mask < 0.5, pred)
    
    im1 = axes[0].imshow(actual_masked, cmap=cmap, vmin=vmin, vmax=vmax)
    axes[0].set_title('Actual Chl-a', fontsize=14, fontweight='bold')
    axes[0].axis('off')
    cbar1 = plt.colorbar(im1, ax=axes[0], fraction=0.046, pad=0.04)
    cbar1.set_label('ug/L', fontsize=11)
    
    im2 = axes[1].imshow(pred_masked, cmap=cmap, vmin=vmin, vmax=vmax)
    axes[1].set_title('Predicted Chl-a', fontsize=14, fontweight='bold')
    axes[1].axis('off')
    cbar2 = plt.colorbar(im2, ax=axes[1], fraction=0.046, pad=0.04)
    cbar2.set_label('ug/L', fontsize=11)
    
    if stats:
        suptitle = f'{date_str}  |  Actual: {stats["actual_mean"]:.1f}  |  Pred: {stats["pred_mean"]:.1f}  |  MAE: {stats["mae"]:.1f}  |  R: {stats["corr"]:.3f}'
    else:
        suptitle = date_str
    
    plt.suptitle(suptitle, fontsize=13, fontweight='bold', y=0.98)
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()


def plot_yearly_summary(year_data, year, save_path):
    """연도별 종합 그림 (여러 날짜를 한 그림에)"""
    n_images = len(year_data)
    if n_images == 0:
        return
    
    # 레이아웃 계산
    n_cols = min(4, n_images)
    n_rows = (n_images + n_cols - 1) // n_cols
    
    fig, axes = plt.subplots(n_rows, n_cols * 2, figsize=(5 * n_cols, 4 * n_rows))
    
    if n_rows == 1 and n_cols == 1:
        axes = np.array([[axes[0], axes[1]]])
    elif n_rows == 1:
        axes = axes.reshape(1, -1)
    
    cmap = get_chla_cmap()
    
    for idx, data in enumerate(year_data):
        row = idx // n_cols
        col_base = (idx % n_cols) * 2
        
        ax_actual = axes[row, col_base] if n_rows > 1 else axes[col_base]
        ax_pred = axes[row, col_base + 1] if n_rows > 1 else axes[col_base + 1]
        
        actual_masked = np.ma.masked_where(data['mask'] < 0.5, data['actual'])
        pred_masked = np.ma.masked_where(data['mask'] < 0.5, data['pred'])
        
        ax_actual.imshow(actual_masked, cmap=cmap, vmin=0, vmax=100)
        ax_actual.set_title(f"{data['date']}\nActual: {data['actual_mean']:.0f}", fontsize=9)
        ax_actual.axis('off')
        
        ax_pred.imshow(pred_masked, cmap=cmap, vmin=0, vmax=100)
        ax_pred.set_title(f"Pred: {data['pred_mean']:.0f}\nMAE: {data['mae']:.1f}", fontsize=9)
        ax_pred.axis('off')
    
    # 빈 axes 숨기기
    total_axes = n_rows * n_cols * 2
    for idx in range(n_images * 2, total_axes):
        row = idx // (n_cols * 2)
        col = idx % (n_cols * 2)
        if n_rows > 1:
            axes[row, col].axis('off')
        else:
            axes[col].axis('off')
    
    plt.suptitle(f'{year}년 Chl-a 예측 결과 (Actual vs Predicted)', fontsize=16, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()


def main():
    print("=" * 60)
    print("  시기별 Actual vs Predicted Chl-a 비교 그림 생성")
    print("=" * 60)
    
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")
    
    # 모델 로드
    model = AlgaeNet(in_channels=8, weather_dim=7).to(device)
    model_path = MODEL_DIR / 'best_model.pth'
    if not model_path.exists():
        print(f"[ERROR] 모델 파일 없음: {model_path}")
        return
    
    model.load_state_dict(torch.load(model_path, map_location=device))
    model.eval()
    print(">> 모델 로드 완료")
    
    # 데이터 로더
    sentinel_loader = SentinelLoader(WATER_BODY_SHP)
    weather_proc = WeatherProcessor(WEATHER_FILE)
    
    # 개별 이미지 폴더 생성
    individual_dir = OUTPUT_DIR / '개별'
    individual_dir.mkdir(exist_ok=True)
    
    # 위성 영상 폴더
    folders = sorted(SENTINEL_DIR.glob('S2*_MSIL2A_*.SAFE'))
    print(f">> 대상 영상: {len(folders)}개\n")
    
    # 연도별 데이터 저장
    yearly_data = defaultdict(list)
    results_summary = []
    
    for i, folder in enumerate(folders):
        try:
            date_str = folder.name.split('_')[2][:8]
            date = datetime.strptime(date_str, '%Y%m%d')
            year = date.year
            date_formatted = date.strftime('%Y-%m-%d')
            
            data = sentinel_loader.load(folder)
            weather_seq = weather_proc.get_weather_sequence(date, seq_len=14)
            
            features = torch.from_numpy(data['features']).float().unsqueeze(0).to(device)
            weather = torch.from_numpy(weather_seq).float().unsqueeze(0).to(device)
            mask = data['mask']
            
            with torch.no_grad():
                pred_chla = model(features, weather).squeeze().cpu().numpy()
            
            actual_chla = data['chla_map']
            
            valid_mask = mask > 0.5
            actual_valid = actual_chla[valid_mask]
            pred_valid = pred_chla[valid_mask]
            
            actual_mean = actual_valid.mean()
            pred_mean = pred_valid.mean()
            mae = np.abs(actual_valid - pred_valid).mean()
            corr = np.corrcoef(actual_valid, pred_valid)[0, 1] if len(actual_valid) > 1 else 0
            
            stats = {
                'actual_mean': actual_mean,
                'pred_mean': pred_mean,
                'mae': mae,
                'corr': corr
            }
            
            # 개별 그림 저장
            save_path = individual_dir / f'chla_{date_str}.png'
            plot_chla_comparison_single(actual_chla, pred_chla, mask, date_formatted, save_path, stats)
            
            # 연도별 데이터 저장
            yearly_data[year].append({
                'date': date.strftime('%m-%d'),
                'actual': actual_chla.copy(),
                'pred': pred_chla.copy(),
                'mask': mask.copy(),
                'actual_mean': actual_mean,
                'pred_mean': pred_mean,
                'mae': mae
            })
            
            results_summary.append(stats)
            print(f"  [{i+1:3d}/{len(folders)}] {date_formatted} - Actual: {actual_mean:.1f}, Pred: {pred_mean:.1f}, MAE: {mae:.1f}")
            
        except Exception as e:
            print(f"  [SKIP] {folder.name}: {e}")
    
    # 연도별 종합 그림 생성
    print("\n>> 연도별 종합 그림 생성...")
    yearly_dir = OUTPUT_DIR / '연도별종합'
    yearly_dir.mkdir(exist_ok=True)
    
    for year in sorted(yearly_data.keys()):
        save_path = yearly_dir / f'summary_{year}.png'
        plot_yearly_summary(yearly_data[year], year, save_path)
        print(f"  - {year}년: {len(yearly_data[year])}개 영상")
    
    # 결과 요약
    print("\n" + "=" * 60)
    print(f"  완료!")
    print(f"  - 개별 그림: {individual_dir}")
    print(f"  - 연도별 종합: {yearly_dir}")
    print("=" * 60)
    
    if results_summary:
        avg_mae = np.mean([r['mae'] for r in results_summary])
        avg_corr = np.mean([r['corr'] for r in results_summary])
        print(f"\n  [전체 평균] MAE: {avg_mae:.2f} ug/L, R: {avg_corr:.3f}")


if __name__ == '__main__':
    main()
