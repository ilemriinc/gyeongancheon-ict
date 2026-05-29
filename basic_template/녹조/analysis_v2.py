import torch
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm, LogNorm
from matplotlib import font_manager
from matplotlib.patches import Patch
from pathlib import Path
from datetime import datetime
import platform
import warnings
import os
from scipy import stats

# 모듈 Import (V2 버전)
from model_v2 import AlgaeNet, ndci_to_chla, get_alert_level
from data_utils_v2 import SentinelLoader, WeatherProcessor, get_alert_level_array

warnings.filterwarnings('ignore')

# ============================================================
# 한글 폰트 설정
# ============================================================
def set_korean_font():
    system_name = platform.system()
    font_path = None
    font_name = None
    
    try:
        if system_name == 'Windows':
            possible_paths = [
                "C:/Windows/Fonts/malgun.ttf",
                "C:/Windows/Fonts/NanumGothic.ttf",
                "C:/Windows/Fonts/gulim.ttc",
            ]
            for path in possible_paths:
                if os.path.exists(path):
                    font_path = path
                    break
            if font_path:
                font_manager.fontManager.addfont(font_path)
                font_name = font_manager.FontProperties(fname=font_path).get_name()
            else:
                font_name = 'Malgun Gothic'
        elif system_name == 'Darwin':
            font_name = 'AppleGothic'
        else:
            font_name = 'NanumGothic'
        
        plt.rcParams['font.family'] = font_name
        plt.rcParams['font.sans-serif'] = [font_name, 'DejaVu Sans', 'Arial']
        plt.rcParams['axes.unicode_minus'] = False
        print(f"[OK] Font: {font_name}")
        return font_name
    except Exception as e:
        print(f"[Warning] Font setup failed: {e}")
        return None

KOREAN_FONT = set_korean_font()


# ============================================================
# 설정 및 경로
# ============================================================
BASE_DIR = Path(r'C:\project\ERO_WQ\녹조')
SENTINEL_DIR = BASE_DIR / '위성자료' / '센티넬'
WATER_BODY_SHP = BASE_DIR / '주남저수지유역' / '주남저수지_호내.shp'
WEATHER_FILE = BASE_DIR / '창원기상대' / '155.xlsx'

OUTPUT_DIR = BASE_DIR / 'GPU_예측결과_Chla_회귀'
RESULT_DIR = OUTPUT_DIR / '상세분석_결과'
RESULT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR = OUTPUT_DIR / 'models'


def get_chla_cmap():
    colors = ['#FFFFFF', '#E3F2FD', '#81D4FA', '#4FC3F7', 
              '#FFEB3B', '#FFC107', '#FF9800', '#F44336', '#B71C1C']
    return LinearSegmentedColormap.from_list('chla', colors)


def get_alert_cmap():
    colors = ['#4CAF50', '#FFEB3B', '#FF9800', '#D32F2F']
    cmap = LinearSegmentedColormap.from_list('alert', colors, N=4)
    bounds = [0, 1, 2, 3, 4]
    norm = BoundaryNorm(bounds, cmap.N)
    return cmap, norm


# ============================================================
# 평가 지표 계산
# ============================================================
def calculate_masked_metrics(pred_chla, actual_chla, mask, threshold=25.0):
    valid_mask = mask > 0.5
    
    pred_algae = (pred_chla >= threshold) & valid_mask
    actual_algae = (actual_chla >= threshold) & valid_mask
    
    intersection = (pred_algae & actual_algae).sum()
    union = (pred_algae | actual_algae).sum()
    iou = float(intersection) / float(union) if union > 0 else 1.0
    
    pred_levels = get_alert_level_array(pred_chla)
    actual_levels = get_alert_level_array(actual_chla)
    valid_pred = pred_levels[valid_mask]
    valid_actual = actual_levels[valid_mask]
    alert_match = (valid_pred == valid_actual).mean() if len(valid_pred) > 0 else 0
    
    pred_valid = pred_chla[valid_mask]
    actual_valid = actual_chla[valid_mask]
    mae = np.abs(pred_valid - actual_valid).mean() if len(pred_valid) > 0 else 0
    bias = (pred_valid - actual_valid).mean() if len(pred_valid) > 0 else 0
    rmse = np.sqrt(((pred_valid - actual_valid) ** 2).mean()) if len(pred_valid) > 0 else 0
    
    if len(pred_valid) > 0 and actual_valid.std() > 0:
        ss_res = ((actual_valid - pred_valid) ** 2).sum()
        ss_tot = ((actual_valid - actual_valid.mean()) ** 2).sum()
        r2 = 1 - ss_res / (ss_tot + 1e-6)
    else:
        r2 = 0
    
    if pred_algae.sum() > 0:
        precision = float((pred_algae & actual_algae).sum()) / float(pred_algae.sum())
    else:
        precision = 1.0 if actual_algae.sum() == 0 else 0.0
    
    if actual_algae.sum() > 0:
        recall = float((pred_algae & actual_algae).sum()) / float(actual_algae.sum())
    else:
        recall = 1.0 if pred_algae.sum() == 0 else 0.0
    
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    
    return {
        'iou': iou, 'alert_match': alert_match, 'mae': mae, 'rmse': rmse,
        'bias': bias, 'r2': r2, 'precision': precision, 'recall': recall, 'f1': f1
    }


# ============================================================
# [핵심] 개별 이미지 픽셀별 비교 그래프
# ============================================================
def plot_pixel_scatter_individual(results, output_dir):
    """
    각 이미지별로 픽셀 단위 실제 vs 예측 Chl-a 산점도 생성
    """
    print(f"\n[5] Individual Pixel Scatter Plots ({len(results)} images)...")
    save_dir = output_dir / '5_pixel_scatter'
    save_dir.mkdir(exist_ok=True)
    
    for i, res in enumerate(results):
        date_str = res['date_str']
        mask = res['mask'] > 0.5
        
        actual = res['label_chla'][mask].flatten()
        pred = res['pred_chla'][mask].flatten()
        
        # 통계 계산
        corr = np.corrcoef(actual, pred)[0, 1] if len(actual) > 1 else 0
        mae = np.abs(actual - pred).mean()
        bias = (pred - actual).mean()
        rmse = np.sqrt(((actual - pred) ** 2).mean())
        
        # R² 계산
        ss_res = ((actual - pred) ** 2).sum()
        ss_tot = ((actual - actual.mean()) ** 2).sum()
        r2 = 1 - ss_res / (ss_tot + 1e-6) if ss_tot > 0 else 0
        
        # 그래프 생성
        fig, axes = plt.subplots(1, 3, figsize=(18, 6))
        
        # (1) 산점도 with 밀도
        if len(actual) > 1000:
            # 픽셀이 많으면 2D 히스토그램
            h = axes[0].hist2d(actual, pred, bins=80, cmap='YlOrRd', 
                               norm=LogNorm(vmin=1), range=[[0, 150], [0, 150]])
            plt.colorbar(h[3], ax=axes[0], label='Pixel Count (log)')
        else:
            # 픽셀이 적으면 일반 산점도
            axes[0].scatter(actual, pred, alpha=0.5, s=10, c='steelblue')
        
        # 1:1 라인 및 경보 기준선
        axes[0].plot([0, 150], [0, 150], 'b--', linewidth=2, label='1:1 Line')
        axes[0].axhline(y=25, color='orange', linestyle=':', linewidth=1.5, alpha=0.7)
        axes[0].axvline(x=25, color='orange', linestyle=':', linewidth=1.5, alpha=0.7)
        axes[0].axhline(y=15, color='yellow', linestyle=':', linewidth=1.5, alpha=0.5)
        axes[0].axvline(x=15, color='yellow', linestyle=':', linewidth=1.5, alpha=0.5)
        
        # 회귀선
        if len(actual) > 10:
            slope, intercept, _, _, _ = stats.linregress(actual, pred)
            x_line = np.linspace(0, 150, 100)
            axes[0].plot(x_line, slope * x_line + intercept, 'r-', linewidth=2, 
                        label=f'Fit: y={slope:.2f}x+{intercept:.1f}')
        
        axes[0].set_xlabel('Actual Chl-a (ug/L)', fontsize=12)
        axes[0].set_ylabel('Predicted Chl-a (ug/L)', fontsize=12)
        axes[0].set_xlim(0, 150)
        axes[0].set_ylim(0, 150)
        axes[0].set_title(f'{date_str} - Pixel-wise Comparison', fontsize=14, fontweight='bold')
        axes[0].legend(loc='upper left', fontsize=10)
        axes[0].grid(True, alpha=0.3)
        
        # 통계 박스
        stats_text = (f'N = {len(actual):,} pixels\n'
                      f'R = {corr:.3f}\n'
                      f'R² = {r2:.3f}\n'
                      f'MAE = {mae:.2f} ug/L\n'
                      f'RMSE = {rmse:.2f} ug/L\n'
                      f'Bias = {bias:+.2f} ug/L')
        axes[0].text(0.97, 0.03, stats_text, transform=axes[0].transAxes, fontsize=10,
                     verticalalignment='bottom', horizontalalignment='right',
                     bbox=dict(boxstyle='round', facecolor='white', alpha=0.9))
        
        # (2) 오차 히스토그램
        errors = pred - actual
        axes[1].hist(errors, bins=50, color='steelblue', alpha=0.7, edgecolor='black')
        axes[1].axvline(x=0, color='red', linestyle='--', linewidth=2, label='Zero Error')
        axes[1].axvline(x=errors.mean(), color='orange', linestyle='-', linewidth=2, 
                        label=f'Mean: {errors.mean():+.2f}')
        axes[1].set_xlabel('Prediction Error (Pred - Actual) [ug/L]', fontsize=12)
        axes[1].set_ylabel('Pixel Count', fontsize=12)
        axes[1].set_title('Error Distribution', fontsize=14, fontweight='bold')
        axes[1].legend(fontsize=10)
        axes[1].grid(True, alpha=0.3)
        
        # 오차 백분위수
        pct_text = (f'10th: {np.percentile(errors, 10):+.1f}\n'
                    f'25th: {np.percentile(errors, 25):+.1f}\n'
                    f'50th: {np.percentile(errors, 50):+.1f}\n'
                    f'75th: {np.percentile(errors, 75):+.1f}\n'
                    f'90th: {np.percentile(errors, 90):+.1f}')
        axes[1].text(0.97, 0.97, pct_text, transform=axes[1].transAxes, fontsize=9,
                     verticalalignment='top', horizontalalignment='right',
                     bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.9))
        
        # (3) 오차 공간 분포 맵
        error_map = np.zeros_like(res['pred_chla'])
        error_map[mask] = (res['pred_chla'] - res['label_chla'])[mask]
        error_map[~mask] = np.nan
        
        im = axes[2].imshow(error_map, cmap='RdBu_r', vmin=-50, vmax=50)
        axes[2].set_title('Spatial Error Distribution', fontsize=14, fontweight='bold')
        axes[2].axis('off')
        cbar = plt.colorbar(im, ax=axes[2], fraction=0.046, shrink=0.8)
        cbar.set_label('Error (Pred - Actual) [ug/L]', fontsize=10)
        
        # 범례 텍스트
        axes[2].text(0.5, -0.05, 'Red = Over-prediction, Blue = Under-prediction', 
                     transform=axes[2].transAxes, fontsize=10, ha='center')
        
        plt.suptitle(f'Junam Reservoir - {date_str} Pixel-wise Analysis', 
                     fontsize=16, fontweight='bold', y=1.02)
        plt.tight_layout()
        plt.savefig(save_dir / f'pixel_{date_str}.png', dpi=120, bbox_inches='tight')
        plt.close()
        
        if (i+1) % 10 == 0:
            print(f"  - {i+1}/{len(results)} saved")
    
    print(f"  - Individual pixel scatter plots saved to: {save_dir}")


# ============================================================
# 전체 픽셀 종합 비교
# ============================================================
def plot_pixel_scatter_overall(results, output_dir):
    """
    전체 데이터의 픽셀 종합 비교 (밀도 플롯)
    """
    print("\n[6] Overall Pixel Scatter Analysis...")
    save_dir = output_dir / '6_pixel_overall'
    save_dir.mkdir(exist_ok=True)
    
    # 모든 픽셀 수집
    all_actual = []
    all_pred = []
    all_years = []
    
    for res in results:
        mask = res['mask'] > 0.5
        all_actual.extend(res['label_chla'][mask].flatten())
        all_pred.extend(res['pred_chla'][mask].flatten())
        all_years.extend([res['date'].year] * mask.sum())
    
    all_actual = np.array(all_actual)
    all_pred = np.array(all_pred)
    all_years = np.array(all_years)
    
    print(f"  - Total pixels: {len(all_actual):,}")
    
    # 통계
    corr = np.corrcoef(all_actual, all_pred)[0, 1]
    mae = np.abs(all_actual - all_pred).mean()
    rmse = np.sqrt(((all_actual - all_pred) ** 2).mean())
    bias = (all_pred - all_actual).mean()
    ss_res = ((all_actual - all_pred) ** 2).sum()
    ss_tot = ((all_actual - all_actual.mean()) ** 2).sum()
    r2 = 1 - ss_res / (ss_tot + 1e-6)
    
    # ==========================================
    # 1. 전체 픽셀 밀도 플롯
    # ==========================================
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    
    # 2D 히스토그램
    h = axes[0].hist2d(all_actual, all_pred, bins=100, cmap='YlOrRd', 
                       norm=LogNorm(vmin=1), range=[[0, 150], [0, 150]])
    axes[0].plot([0, 150], [0, 150], 'b--', linewidth=2.5, label='1:1 Line')
    axes[0].axhline(y=25, color='orange', linestyle=':', linewidth=2, alpha=0.8)
    axes[0].axvline(x=25, color='orange', linestyle=':', linewidth=2, alpha=0.8)
    axes[0].axhline(y=15, color='yellow', linestyle=':', linewidth=2, alpha=0.6)
    axes[0].axvline(x=15, color='yellow', linestyle=':', linewidth=2, alpha=0.6)
    
    # 회귀선
    slope, intercept, _, _, _ = stats.linregress(all_actual, all_pred)
    x_line = np.linspace(0, 150, 100)
    axes[0].plot(x_line, slope * x_line + intercept, 'r-', linewidth=2.5, 
                label=f'Fit: y={slope:.3f}x+{intercept:.2f}')
    
    axes[0].set_xlabel('Actual Chl-a (ug/L)', fontsize=14)
    axes[0].set_ylabel('Predicted Chl-a (ug/L)', fontsize=14)
    axes[0].set_xlim(0, 150)
    axes[0].set_ylim(0, 150)
    axes[0].set_title('All Pixels: Actual vs Predicted Chl-a', fontsize=16, fontweight='bold')
    axes[0].legend(loc='upper left', fontsize=11)
    axes[0].grid(True, alpha=0.3)
    plt.colorbar(h[3], ax=axes[0], label='Pixel Count (log scale)')
    
    # 통계 박스
    stats_text = (f'Total Pixels: {len(all_actual):,}\n'
                  f'━━━━━━━━━━━━━━━\n'
                  f'R = {corr:.4f}\n'
                  f'R² = {r2:.4f}\n'
                  f'MAE = {mae:.2f} ug/L\n'
                  f'RMSE = {rmse:.2f} ug/L\n'
                  f'Bias = {bias:+.2f} ug/L')
    axes[0].text(0.97, 0.03, stats_text, transform=axes[0].transAxes, fontsize=11,
                 verticalalignment='bottom', horizontalalignment='right',
                 bbox=dict(boxstyle='round', facecolor='white', alpha=0.95),
                 family='monospace')
    
    # 오차 분포
    errors = all_pred - all_actual
    axes[1].hist(errors, bins=100, color='steelblue', alpha=0.7, edgecolor='black', linewidth=0.5)
    axes[1].axvline(x=0, color='red', linestyle='--', linewidth=2.5, label='Zero')
    axes[1].axvline(x=errors.mean(), color='orange', linestyle='-', linewidth=2.5, 
                    label=f'Mean: {errors.mean():+.2f}')
    axes[1].set_xlabel('Prediction Error (Pred - Actual) [ug/L]', fontsize=14)
    axes[1].set_ylabel('Pixel Count', fontsize=14)
    axes[1].set_title('Error Distribution (All Pixels)', fontsize=16, fontweight='bold')
    axes[1].legend(fontsize=11)
    axes[1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(save_dir / 'pixel_scatter_all.png', dpi=150, bbox_inches='tight')
    plt.close()
    
    # ==========================================
    # 2. 연도별 픽셀 비교
    # ==========================================
    years = sorted(set(all_years))
    n_years = len(years)
    n_cols = min(4, n_years)
    n_rows = (n_years + n_cols - 1) // n_cols
    
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(5*n_cols, 5*n_rows))
    axes = np.atleast_2d(axes)
    if n_rows == 1:
        axes = axes.reshape(1, -1)
    
    for idx, year in enumerate(years):
        ax = axes[idx // n_cols, idx % n_cols]
        mask = all_years == year
        actual_year = all_actual[mask]
        pred_year = all_pred[mask]
        
        if len(actual_year) > 500:
            ax.hist2d(actual_year, pred_year, bins=50, cmap='YlOrRd', 
                      norm=LogNorm(vmin=1), range=[[0, 120], [0, 120]])
        else:
            ax.scatter(actual_year, pred_year, alpha=0.5, s=15, c='steelblue')
        
        ax.plot([0, 120], [0, 120], 'b--', linewidth=2)
        
        # 통계
        if len(actual_year) > 1:
            corr_y = np.corrcoef(actual_year, pred_year)[0, 1]
            mae_y = np.abs(actual_year - pred_year).mean()
            bias_y = (pred_year - actual_year).mean()
            
            stats_text = f'N={len(actual_year):,}\nR={corr_y:.3f}\nMAE={mae_y:.1f}\nBias={bias_y:+.1f}'
            ax.text(0.97, 0.03, stats_text, transform=ax.transAxes, fontsize=9,
                    verticalalignment='bottom', horizontalalignment='right',
                    bbox=dict(boxstyle='round', facecolor='white', alpha=0.9))
        
        ax.set_xlabel('Actual (ug/L)', fontsize=10)
        ax.set_ylabel('Predicted (ug/L)', fontsize=10)
        ax.set_title(f'{year}', fontsize=13, fontweight='bold')
        ax.set_xlim(0, 120)
        ax.set_ylim(0, 120)
        ax.grid(True, alpha=0.3)
    
    # 빈 subplot 숨기기
    for idx in range(len(years), n_rows * n_cols):
        axes[idx // n_cols, idx % n_cols].axis('off')
    
    plt.suptitle('Pixel-wise Comparison by Year', fontsize=18, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(save_dir / 'pixel_scatter_by_year.png', dpi=150, bbox_inches='tight')
    plt.close()
    
    # ==========================================
    # 3. 농도 구간별 비교
    # ==========================================
    fig, axes = plt.subplots(2, 2, figsize=(14, 12))
    
    bins = [(0, 15, 'Normal (0-15 ug/L)', '#4CAF50'),
            (15, 25, 'Concern (15-25 ug/L)', '#FFEB3B'),
            (25, 100, 'Warning (25-100 ug/L)', '#FF9800'),
            (100, 500, 'Outbreak (>100 ug/L)', '#D32F2F')]
    
    for idx, (low, high, label, color) in enumerate(bins):
        ax = axes[idx // 2, idx % 2]
        mask = (all_actual >= low) & (all_actual < high)
        actual_bin = all_actual[mask]
        pred_bin = all_pred[mask]
        
        if len(actual_bin) > 0:
            if len(actual_bin) > 500:
                ax.hist2d(actual_bin, pred_bin, bins=40, cmap='YlOrRd', 
                          norm=LogNorm(vmin=1))
            else:
                ax.scatter(actual_bin, pred_bin, alpha=0.5, s=15, c=color)
            
            ax.plot([low, high], [low, high], 'b--', linewidth=2)
            
            # 회귀선
            if len(actual_bin) > 10:
                slope, intercept, r_value, _, _ = stats.linregress(actual_bin, pred_bin)
                x_line = np.linspace(low, high, 50)
                ax.plot(x_line, slope * x_line + intercept, 'r-', linewidth=2)
            
            mae_bin = np.abs(actual_bin - pred_bin).mean()
            bias_bin = (pred_bin - actual_bin).mean()
            corr_bin = np.corrcoef(actual_bin, pred_bin)[0, 1] if len(actual_bin) > 1 else 0
            
            stats_text = f'N = {len(actual_bin):,}\nR = {corr_bin:.3f}\nMAE = {mae_bin:.2f}\nBias = {bias_bin:+.2f}'
            ax.text(0.97, 0.03, stats_text, transform=ax.transAxes, fontsize=10,
                    verticalalignment='bottom', horizontalalignment='right',
                    bbox=dict(boxstyle='round', facecolor='white', alpha=0.9))
        
        ax.set_xlabel('Actual Chl-a (ug/L)', fontsize=11)
        ax.set_ylabel('Predicted Chl-a (ug/L)', fontsize=11)
        ax.set_title(label, fontsize=13, fontweight='bold', color=color if color != '#FFEB3B' else '#B8860B')
        ax.grid(True, alpha=0.3)
    
    plt.suptitle('Pixel-wise Comparison by Concentration Range', fontsize=16, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_dir / 'pixel_scatter_by_concentration.png', dpi=150, bbox_inches='tight')
    plt.close()
    
    # ==========================================
    # 4. 상세 통계 리포트 저장
    # ==========================================
    report = f"""
================================================================================
              PIXEL-WISE COMPARISON REPORT
================================================================================
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
Total Pixels: {len(all_actual):,}

================================================================================
                         OVERALL STATISTICS
================================================================================
Correlation (R)     : {corr:.4f}
R-squared (R²)      : {r2:.4f}
MAE                 : {mae:.2f} ug/L
RMSE                : {rmse:.2f} ug/L
Bias                : {bias:+.2f} ug/L
Slope               : {slope:.4f}
Intercept           : {intercept:.2f}

================================================================================
                         ERROR PERCENTILES
================================================================================
 5th percentile     : {np.percentile(errors, 5):+.2f} ug/L
10th percentile     : {np.percentile(errors, 10):+.2f} ug/L
25th percentile     : {np.percentile(errors, 25):+.2f} ug/L
50th percentile     : {np.percentile(errors, 50):+.2f} ug/L
75th percentile     : {np.percentile(errors, 75):+.2f} ug/L
90th percentile     : {np.percentile(errors, 90):+.2f} ug/L
95th percentile     : {np.percentile(errors, 95):+.2f} ug/L

================================================================================
                         BY YEAR
================================================================================
Year        N Pixels       R        MAE      Bias
------------------------------------------------
"""
    for year in years:
        mask = all_years == year
        a, p = all_actual[mask], all_pred[mask]
        r = np.corrcoef(a, p)[0, 1] if len(a) > 1 else 0
        m = np.abs(a - p).mean()
        b = (p - a).mean()
        report += f"{year}    {mask.sum():10,}    {r:.3f}    {m:6.2f}    {b:+6.2f}\n"
    
    report += """
================================================================================
                         BY CONCENTRATION RANGE
================================================================================
Range              N Pixels       R        MAE      Bias
--------------------------------------------------------
"""
    for low, high, label, _ in bins:
        mask = (all_actual >= low) & (all_actual < high)
        if mask.sum() > 0:
            a, p = all_actual[mask], all_pred[mask]
            r = np.corrcoef(a, p)[0, 1] if len(a) > 1 else 0
            m = np.abs(a - p).mean()
            b = (p - a).mean()
            report += f"{label:18s} {mask.sum():10,}    {r:.3f}    {m:6.2f}    {b:+6.2f}\n"
    
    report += "================================================================================\n"
    
    with open(save_dir / 'pixel_comparison_report.txt', 'w', encoding='utf-8') as f:
        f.write(report)
    
    print(f"  - Overall pixel analysis saved to: {save_dir}")


# ============================================================
# 기존 분석 함수들 (간략화)
# ============================================================
def visualize_individual_predictions(results, output_dir):
    print(f"\n[1] Individual Prediction Visualization ({len(results)} images)...")
    save_dir = output_dir / '1_individual_predictions'
    save_dir.mkdir(exist_ok=True)
    
    chla_cmap = get_chla_cmap()
    alert_cmap, alert_norm = get_alert_cmap()
    
    for i, res in enumerate(results):
        date_str = res['date_str']
        fig, axes = plt.subplots(2, 4, figsize=(20, 10))
        alert_name, _, _ = get_alert_level(res['pred_chla_mean'])
        
        fig.suptitle(f'Junam Reservoir Chl-a - {date_str} | IoU={res["iou"]:.3f} | {alert_name}', 
                     fontsize=16, fontweight='bold')
        
        # Row 1
        axes[0, 0].imshow(res['rgb']); axes[0, 0].set_title('RGB'); axes[0, 0].axis('off')
        im = axes[0, 1].imshow(res['ndci_map'], cmap='RdYlGn', vmin=-0.2, vmax=0.5)
        axes[0, 1].set_title(f'NDCI ({res["ndci_mean"]:.3f})'); axes[0, 1].axis('off')
        plt.colorbar(im, ax=axes[0, 1], fraction=0.046)
        
        im = axes[0, 2].imshow(res['label_chla'] * res['mask'], cmap=chla_cmap, vmin=0, vmax=150)
        axes[0, 2].set_title(f'Actual: {res["actual_chla_mean"]:.1f} ug/L'); axes[0, 2].axis('off')
        plt.colorbar(im, ax=axes[0, 2], fraction=0.046)
        
        im = axes[0, 3].imshow(res['pred_chla'] * res['mask'], cmap=chla_cmap, vmin=0, vmax=150)
        axes[0, 3].set_title(f'Predicted: {res["pred_chla_mean"]:.1f} ug/L'); axes[0, 3].axis('off')
        plt.colorbar(im, ax=axes[0, 3], fraction=0.046)
        
        # Row 2
        mask = res['mask']
        pred_algae = (res['pred_chla'] >= 25) & (mask > 0.5)
        actual_algae = (res['label_chla'] >= 25) & (mask > 0.5)
        comparison = np.zeros((*res['pred_chla'].shape, 3))
        comparison[actual_algae & ~pred_algae] = [0, 0, 1]
        comparison[pred_algae & ~actual_algae] = [1, 0, 0]
        comparison[pred_algae & actual_algae] = [0, 1, 0]
        comparison[mask < 0.5] = [0.8, 0.8, 0.8]
        axes[1, 0].imshow(comparison)
        axes[1, 0].set_title(f'IoU = {res["iou"]:.3f}'); axes[1, 0].axis('off')
        
        pred_alert = get_alert_level_array(res['pred_chla']) * res['mask']
        axes[1, 1].imshow(pred_alert, cmap=alert_cmap, norm=alert_norm)
        axes[1, 1].set_title('Alert Level'); axes[1, 1].axis('off')
        
        valid_mask = res['mask'] > 0.5
        axes[1, 2].scatter(res['label_chla'][valid_mask].flatten()[::5], 
                           res['pred_chla'][valid_mask].flatten()[::5], alpha=0.3, s=10)
        axes[1, 2].plot([0, 150], [0, 150], 'r--'); axes[1, 2].set_xlim(0, 150); axes[1, 2].set_ylim(0, 150)
        axes[1, 2].set_title('Actual vs Predicted'); axes[1, 2].grid(True, alpha=0.3)
        
        axes[1, 3].axis('off')
        info = f"IoU: {res['iou']:.3f}\nMAE: {res['mae']:.1f}\nBias: {res['bias']:+.1f}\nF1: {res['f1']:.3f}"
        axes[1, 3].text(0.5, 0.5, info, transform=axes[1, 3].transAxes, fontsize=14, 
                        ha='center', va='center', bbox=dict(boxstyle='round', facecolor='lightcyan'))
        
        plt.tight_layout()
        plt.savefig(save_dir / f'pred_{date_str}.png', dpi=100, bbox_inches='tight')
        plt.close()
        
        if (i+1) % 10 == 0: print(f"  - {i+1}/{len(results)} saved")


def forecast_2025(results, output_dir):
    print("\n[2] 2025 Forecast...")
    save_dir = output_dir / '2_2025_forecast'
    save_dir.mkdir(exist_ok=True)
    
    df = pd.DataFrame(results)
    df['date'] = pd.to_datetime(df['date'])
    df_2025 = df[df['date'].dt.year == 2025].sort_values('date')
    if len(df_2025) == 0: return
    
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.plot(df_2025['date'], df_2025['actual_chla_mean'], 'b-o', label='Actual')
    ax.plot(df_2025['date'], df_2025['pred_chla_mean'], 'g--s', label='Predicted')
    ax.axhline(y=25, color='orange', linestyle=':')
    ax.legend(); ax.grid(True, alpha=0.3)
    ax.set_title('2025 Chl-a Prediction', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_dir / '2025_forecast.png', dpi=150)
    plt.close()


def analyze_overall_performance(results, output_dir):
    print("\n[3] Overall Performance...")
    save_dir = output_dir / '3_performance_analysis'
    save_dir.mkdir(exist_ok=True)
    
    df = pd.DataFrame(results)
    df['date'] = pd.to_datetime(df['date'])
    df['year'] = df['date'].dt.year
    
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    
    axes[0, 0].hist(df['iou'], bins=20, color='steelblue', alpha=0.7)
    axes[0, 0].axvline(x=df['iou'].mean(), color='red', linestyle='--')
    axes[0, 0].set_title('IoU Distribution')
    
    axes[0, 1].hist(df['bias'], bins=20, color='coral', alpha=0.7)
    axes[0, 1].axvline(x=0, color='black', linestyle='--')
    axes[0, 1].set_title('Bias Distribution')
    
    axes[1, 0].scatter(df['actual_chla_mean'], df['pred_chla_mean'], alpha=0.6)
    axes[1, 0].plot([0, df['actual_chla_mean'].max()], [0, df['actual_chla_mean'].max()], 'r--')
    axes[1, 0].set_title('Actual vs Predicted (Image Mean)')
    
    df.boxplot(column='iou', by='year', ax=axes[1, 1])
    axes[1, 1].set_title('IoU by Year'); plt.suptitle('')
    
    plt.tight_layout()
    plt.savefig(save_dir / 'performance_dashboard.png', dpi=150)
    plt.close()


# ============================================================
# 메인 함수
# ============================================================
def analyze():
    print("=" * 70)
    print("   Junam Reservoir Chl-a Prediction Analysis V2.2")
    print("   [NEW] Pixel-wise Comparison Analysis")
    print("=" * 70)

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")
    
    model = AlgaeNet(in_channels=8, weather_dim=7).to(device)
    model_path = MODEL_DIR / 'best_model.pth'
    if not model_path.exists():
        print(f"[ERROR] Model not found: {model_path}")
        return

    model.load_state_dict(torch.load(model_path, map_location=device))
    model.eval()
    print(">> Model loaded")
    
    sentinel_loader = SentinelLoader(WATER_BODY_SHP)
    weather_proc = WeatherProcessor(WEATHER_FILE)
    
    folders = sorted(SENTINEL_DIR.glob('S2*_MSIL2A_*.SAFE'))
    print(f">> Target images: {len(folders)}")
    
    results = []
    print("\n[Inference...]")
    for i, folder in enumerate(folders):
        try:
            date_str = folder.name.split('_')[2][:8]
            date = datetime.strptime(date_str, '%Y%m%d')
            
            data = sentinel_loader.load(folder)
            weather_seq = weather_proc.get_weather_sequence(date, seq_len=14)
            
            features = torch.from_numpy(data['features']).float().unsqueeze(0).to(device)
            weather = torch.from_numpy(weather_seq).float().unsqueeze(0).to(device)
            mask = data['mask']
            
            with torch.no_grad():
                pred_chla = model(features, weather).squeeze().cpu().numpy()
            
            metrics = calculate_masked_metrics(pred_chla, data['chla_map'], mask)
            
            valid_mask = mask > 0.5
            pred_mean = pred_chla[valid_mask].mean() if valid_mask.sum() > 0 else 0
            actual_mean = data['chla_map'][valid_mask].mean() if valid_mask.sum() > 0 else 0
            
            results.append({
                'date': date, 'date_str': date_str,
                'rgb': data['rgb'], 'ndci_map': data['ndci_map'], 'ndci_mean': data['ndci_mean'],
                'label_chla': data['chla_map'], 'actual_chla_mean': actual_mean,
                'pred_chla': pred_chla, 'pred_chla_mean': pred_mean,
                'mask': mask, **metrics
            })
            
            if (i+1) % 10 == 0: print(f"  - {i+1}/{len(folders)} done")
        except Exception as e:
            print(f"  [Skip] {folder.name}: {e}")
    
    if not results: return

    # 분석 실행
    visualize_individual_predictions(results, RESULT_DIR)
    forecast_2025(results, RESULT_DIR)
    analyze_overall_performance(results, RESULT_DIR)
    
    # [핵심 추가] 픽셀별 비교 분석
    plot_pixel_scatter_individual(results, RESULT_DIR)  # 개별 이미지별
    plot_pixel_scatter_overall(results, RESULT_DIR)     # 전체 종합
    
    # CSV 저장
    df_results = pd.DataFrame([{
        'date': r['date_str'], 'year': r['date'].year, 'month': r['date'].month,
        'actual_chla': round(r['actual_chla_mean'], 2), 'pred_chla': round(r['pred_chla_mean'], 2),
        'iou': round(r['iou'], 3), 'mae': round(r['mae'], 2), 'bias': round(r['bias'], 2),
        'f1': round(r['f1'], 3), 'alert_level': get_alert_level(r['pred_chla_mean'])[0]
    } for r in results])
    df_results.to_csv(RESULT_DIR / 'all_predictions.csv', index=False, encoding='utf-8-sig')
    
    print("\n" + "=" * 70)
    print("                    ANALYSIS COMPLETE")
    print("=" * 70)
    print(f"  Results: {RESULT_DIR}")
    print(f"  Mean IoU: {df_results['iou'].mean():.3f}, MAE: {df_results['mae'].mean():.2f}, Bias: {df_results['bias'].mean():+.2f}")
    print("=" * 70)


if __name__ == '__main__':
    analyze()
