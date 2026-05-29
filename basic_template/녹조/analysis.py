import torch
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib import font_manager, rc
from pathlib import Path
from datetime import datetime
import platform
import warnings

# 모듈 Import
from model import AlgaeNet
from data_utils import SentinelLoader, WeatherProcessor

warnings.filterwarnings('ignore')

# ============================================================
# 한글 폰트 설정 (강화됨)
# ============================================================
def set_korean_font():
    """운영체제에 따른 한글 폰트 자동 설정"""
    system_name = platform.system()
    
    try:
        if system_name == 'Windows':
            # 맑은 고딕 (Windows 표준)
            font_path = "c:/Windows/Fonts/malgun.ttf"
            font_name = font_manager.FontProperties(fname=font_path).get_name()
            rc('font', family=font_name)
        elif system_name == 'Darwin':
            # Mac OS
            rc('font', family='AppleGothic')
        else:
            # Linux (Colab 등)
            rc('font', family='NanumGothic')
            
        # 마이너스 기호 깨짐 방지
        plt.rcParams['axes.unicode_minus'] = False
        print(f"✓ 한글 폰트 설정 완료: {plt.rcParams['font.family'][0]}")
        
    except Exception as e:
        print(f"[경고] 한글 폰트 설정 실패: {e}")
        print("기본 폰트로 진행합니다. 한글이 깨질 수 있습니다.")

# 초기화 시 바로 실행
set_korean_font()

# ============================================================
# 설정 및 경로
# ============================================================
BASE_DIR = Path(r'C:\project\ERO_WQ\녹조')
SENTINEL_DIR = BASE_DIR / '위성자료' / '센티넬'
WATER_BODY_SHP = BASE_DIR / '주남저수지유역' / '주남저수지_호내.shp'
WEATHER_FILE = BASE_DIR / '창원기상대' / '155.xlsx'

OUTPUT_DIR = BASE_DIR / 'GPU_예측결과_LSTM'
RESULT_DIR = OUTPUT_DIR / '상세분석_결과'
RESULT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR = OUTPUT_DIR / 'models'

def get_algae_cmap():
    """녹조 시각화를 위한 커스텀 컬러맵"""
    colors = ['#FFFFFF', '#E8F5E9', '#A5D6A7', '#66BB6A', '#2E7D32', '#1B5E20']
    return LinearSegmentedColormap.from_list('algae', colors)

# ============================================================
# 1. 개별 예측 시각화
# ============================================================
def visualize_individual_predictions(results, output_dir):
    print(f"\n[1] 개별 예측 시각화 생성 중... ({len(results)}개)")
    save_dir = output_dir / '1_개별예측'
    save_dir.mkdir(exist_ok=True)
    
    cmap = get_algae_cmap()
    
    for i, res in enumerate(results):
        date_str = res['date_str']
        
        # 캔버스 생성
        fig, axes = plt.subplots(2, 4, figsize=(20, 10))
        
        # 전체 제목 (폰트 크기 키움)
        fig.suptitle(f'주남저수지 녹조 예측 - {date_str} ({res["date"].month}월)', fontsize=20, fontweight='bold')
        
        # --- Row 1 ---
        # 1. RGB 영상
        axes[0, 0].imshow(res['rgb'])
        axes[0, 0].set_title('위성영상 (RGB)', fontsize=12)
        axes[0, 0].axis('off')
        
        # 2. NDCI
        im = axes[0, 1].imshow(res['ndci_map'], cmap='RdYlGn', vmin=-0.2, vmax=0.3)
        axes[0, 1].set_title(f'NDCI (평균: {res["ndci_mean"]:.3f})', fontsize=12)
        axes[0, 1].axis('off')
        plt.colorbar(im, ax=axes[0, 1], fraction=0.046)
        
        # 3. 실제 녹조
        axes[0, 2].imshow(res['label'], cmap='Greens', vmin=0, vmax=1)
        axes[0, 2].set_title(f'실제 녹조 (NDCI 기반)\n{res["actual_ratio"]:.1f}%', fontsize=12)
        axes[0, 2].axis('off')
        
        # 4. 예측 녹조
        im = axes[0, 3].imshow(res['pred_bin'], cmap=cmap, vmin=0, vmax=1)
        axes[0, 3].set_title(f'예측 녹조 (AI 모델)\n{res["pred_ratio"]:.1f}%', fontsize=12)
        axes[0, 3].axis('off')
        plt.colorbar(im, ax=axes[0, 3], fraction=0.046, label='확률')
        
        # --- Row 2 ---
        # 5. 예측 확률 분포 (Histogram)
        prob_valid = res['pred_prob'][res['mask'] > 0.5]
        axes[1, 0].hist(prob_valid, bins=50, color='green', alpha=0.7, edgecolor='black')
        axes[1, 0].axvline(x=0.5, color='red', linestyle='--', linewidth=2, label='임계값')
        axes[1, 0].set_title('예측 확률 분포', fontsize=12)
        axes[1, 0].set_xlabel('녹조 확률')
        axes[1, 0].set_ylabel('픽셀 수')
        axes[1, 0].legend()
        axes[1, 0].grid(True, alpha=0.3)
        
        # 6. 비교 (IoU)
        comparison = np.zeros((*res['pred_bin'].shape, 3))
        # 파랑: 실제만, 초록: 예측만, 노랑: 일치
        label_bin = res['label'] > 0.5
        pred_bin = res['pred_bin'] > 0.5
        
        comparison[label_bin] = [0, 0, 1]     # 실제 (Blue)
        comparison[pred_bin] = [0, 1, 0]      # 예측 (Green)
        comparison[label_bin & pred_bin] = [1, 1, 0] # 일치 (Yellow)
        # 배경은 검정 혹은 마스크 처리
        mask_3d = np.repeat(res['mask'][:, :, np.newaxis], 3, axis=2)
        comparison = comparison * mask_3d
        
        axes[1, 1].imshow(comparison)
        
        # IoU 계산
        intersection = (label_bin & pred_bin).sum()
        union = (label_bin | pred_bin).sum()
        iou = intersection / (union + 1e-6)
        
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor='blue', label='실제만'),
            Patch(facecolor='green', label='예측만'),
            Patch(facecolor='yellow', label='일치'),
        ]
        axes[1, 1].legend(handles=legend_elements, loc='upper right', fontsize=8)
        axes[1, 1].set_title(f'비교 (IoU={iou:.3f})', fontsize=12)
        axes[1, 1].axis('off')
        
        # 7. 오버레이
        axes[1, 2].imshow(res['rgb'])
        overlay = np.zeros((*res['pred_bin'].shape, 4))
        overlay[res['pred_prob'] > 0.3] = [0, 1, 0, 0.3] # 연한 초록
        overlay[res['pred_prob'] > 0.7] = [0, 0.5, 0, 0.6] # 진한 초록
        axes[1, 2].imshow(overlay)
        axes[1, 2].set_title('RGB + 녹조 예측 오버레이', fontsize=12)
        axes[1, 2].axis('off')
        
        # 8. 정보 텍스트 박스
        axes[1, 3].axis('off')
        
        # 날짜 객체 처리
        d = res['date']
        
        # 정보 텍스트 구성
        info_text = (
            f"📅 날짜: {d.year}년 {d.month}월 {d.day}일\n\n"
            f"📊 예측 성능\n"
            f"──────────────\n"
            f"• 예측 점유: {res['pred_ratio']:.1f}%\n"
            f"• 실제 점유: {res['actual_ratio']:.1f}%\n"
            f"• 오차: {res['pred_ratio'] - res['actual_ratio']:+.1f}%\n"
            f"• IoU: {iou:.3f}\n\n"
            f"🌡️ 기상 정보\n"
            f"──────────────\n"
            f"• 기온: {res.get('temp', 0):.1f}°C\n"
            f"• 최고기온: {res.get('temp_max', 0):.1f}°C\n"
            f"• 강수량: {res.get('precip', 0):.1f}mm\n"
            f"• 일사량: {res.get('solar', 0):.1f} MJ/m²\n\n"
            f"🔬 NDCI 정보\n"
            f"──────────────\n"
            f"• 평균 NDCI: {res['ndci_mean']:.4f}"
        )
        
        props = dict(boxstyle='round', facecolor='wheat', alpha=0.3)
        axes[1, 3].text(0.05, 0.95, info_text, transform=axes[1, 3].transAxes, fontsize=11,
                        verticalalignment='top', bbox=props, fontfamily='Malgun Gothic') # 폰트 강제 지정
        
        plt.tight_layout()
        plt.savefig(save_dir / f'pred_{date_str}.png', dpi=100)
        plt.close()
        
        if (i+1) % 10 == 0:
            print(f"  - {i+1}개 저장 완료")

# ============================================================
# 2. 2025년 녹조 예보
# ============================================================
def forecast_2025(results, output_dir):
    print("\n[2] 2025년 녹조 예보 분석 중...")
    save_dir = output_dir / '2_2025예보'
    save_dir.mkdir(exist_ok=True)
    
    # 2025년 데이터 필터링
    df = pd.DataFrame(results)
    df['date'] = pd.to_datetime(df['date'])
    df_2025 = df[df['date'].dt.year == 2025].sort_values('date')
    
    if len(df_2025) == 0:
        print("  ! 2025년 데이터가 없습니다.")
        return

    # 시계열 그래프
    plt.figure(figsize=(14, 7))
    plt.plot(df_2025['date'], df_2025['actual_ratio'], 'b-o', linewidth=2, label='실제 (NDCI > 0.15)')
    plt.plot(df_2025['date'], df_2025['pred_ratio'], 'g--s', linewidth=2, label='예측 (CNN+LSTM)')
    
    plt.title('2025년 주남저수지 녹조 발생 모니터링 및 예측', fontsize=15, fontweight='bold')
    plt.ylabel('녹조 점유율 (%)', fontsize=12)
    plt.grid(True, alpha=0.3)
    plt.legend(fontsize=12)
    plt.xticks(rotation=45)
    
    # 주요 수치 표시
    for _, row in df_2025.iterrows():
        if row['pred_ratio'] > 10: 
            plt.text(row['date'], row['pred_ratio']+1, f"{row['pred_ratio']:.1f}%", 
                     ha='center', va='bottom', fontsize=9, color='green', fontweight='bold')

    plt.tight_layout()
    plt.savefig(save_dir / '2025_forecast_timeseries.png', dpi=150)
    plt.close()
    
    # 예보 리포트 작성
    max_pred = df_2025.loc[df_2025['pred_ratio'].idxmax()]
    avg_pred = df_2025['pred_ratio'].mean()
    corr = df_2025['pred_ratio'].corr(df_2025['actual_ratio'])
    
    report = f"""
    [2025년 주남저수지 녹조 예보 분석 리포트]
    ==================================================
    작성일: {datetime.now().strftime('%Y-%m-%d')}
    분석 대상 영상 수: {len(df_2025)}개
    
    1. 종합 성능 평가
       - 예측-실제 상관계수: {corr:.4f} (1에 가까울수록 정확)
       - 연평균 녹조 점유율: 예측 {avg_pred:.1f}% vs 실제 {df_2025['actual_ratio'].mean():.1f}%
    
    2. 녹조 최대 발생일
       - 날짜: {max_pred['date_str']}
       - 예측 점유율: {max_pred['pred_ratio']:.1f}%
       - 실제 점유율: {max_pred['actual_ratio']:.1f}%
       
    3. 월별 위험도 분석
    """
    
    df_2025['month'] = df_2025['date'].dt.month
    monthly = df_2025.groupby('month')['pred_ratio'].mean()
    
    for month, ratio in monthly.items():
        risk = "안전"
        if ratio > 30: risk = "위험"
        elif ratio > 10: risk = "주의"
        
        report += f"   - {month}월: 평균 {ratio:.1f}% [{risk}]\n"
        
    with open(save_dir / '2025_analysis_report.txt', 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"  - 리포트 저장 완료: {save_dir / '2025_analysis_report.txt'}")

# ============================================================
# 3. 월별/계절별 상세 분석
# ============================================================
def analyze_seasonal_patterns(results, output_dir):
    print("\n[3] 월별/계절별 상세 패턴 분석 중...")
    save_dir = output_dir / '3_계절별분석'
    save_dir.mkdir(exist_ok=True)
    
    df = pd.DataFrame(results)
    df['date'] = pd.to_datetime(df['date'])
    df['month'] = df['date'].dt.month
    
    # 계절 정의
    def get_season(m):
        if m in [3, 4, 5]: return '봄 (Spring)'
        elif m in [6, 7, 8]: return '여름 (Summer)'
        elif m in [9, 10, 11]: return '가을 (Autumn)'
        else: return '겨울 (Winter)'
    
    df['season'] = df['month'].apply(get_season)
    
    # 3-1. 월별 평균 녹조 비교 (Box Plot)
    plt.figure(figsize=(12, 6))
    df.boxplot(column=['pred_ratio', 'actual_ratio'], by='month', layout=(1,2), figsize=(15,6))
    plt.suptitle('월별 녹조 점유율 분포 (좌: 예측, 우: 실제)', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_dir / 'monthly_boxplot.png')
    plt.close()
    
    # 3-2. 계절별 예측 정확도 (Scatter Plot)
    plt.figure(figsize=(10, 8))
    seasons = ['봄 (Spring)', '여름 (Summer)', '가을 (Autumn)', '겨울 (Winter)']
    colors = ['green', 'red', 'orange', 'blue']
    
    for season, color in zip(seasons, colors):
        subset = df[df['season'] == season]
        if len(subset) > 0:
            plt.scatter(subset['actual_ratio'], subset['pred_ratio'], 
                       label=season, color=color, alpha=0.6, s=50)
    
    plt.plot([0, 100], [0, 100], 'k--', alpha=0.3, label='Perfect Fit')
    plt.xlabel('실제 녹조 (%)', fontsize=12)
    plt.ylabel('예측 녹조 (%)', fontsize=12)
    plt.title('계절별 예측 정확도 분포', fontsize=14, fontweight='bold')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.savefig(save_dir / 'seasonal_scatter.png')
    plt.close()

# ============================================================
# 메인 분석 실행 함수
# ============================================================
def analyze():
    print("=" * 70)
    print("   주남저수지 녹조 예측 - 종합 상세 분석")
    print("=" * 70)

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")
    
    # 1. 모델 로드 (LSTM 버전)
    weather_dim = 7
    model = AlgaeNet(in_channels=8, weather_dim=weather_dim).to(device)
    
    model_path = MODEL_DIR / 'best_model.pth'
    if not model_path.exists():
        print("[오류] 모델 파일이 없습니다. train.py를 먼저 실행하세요.")
        return

    model.load_state_dict(torch.load(model_path, map_location=device))
    model.eval()
    print(">> 모델 로드 완료")
    
    # 2. 데이터 준비
    sentinel_loader = SentinelLoader(WATER_BODY_SHP)
    weather_proc = WeatherProcessor(WEATHER_FILE)
    
    folders = sorted(SENTINEL_DIR.glob('S2*_MSIL2A_*.SAFE'))
    print(f">> 분석 대상 영상: 총 {len(folders)}개")
    
    results = []
    
    # 전체 데이터에 대해 추론 수행
    print("\n[데이터 추론 및 분석 데이터 생성 중...]")
    for i, folder in enumerate(folders):
        try:
            date_str = folder.name.split('_')[2][:8]
            date = datetime.strptime(date_str, '%Y%m%d')
            
            # 로드 & 전처리
            data = sentinel_loader.load(folder)
            weather_seq = weather_proc.get_weather_sequence(date, seq_len=14)
            
            # 텐서 변환
            features = torch.from_numpy(data['features']).float().unsqueeze(0).to(device)
            weather = torch.from_numpy(weather_seq).float().unsqueeze(0).to(device)
            mask = data['mask']
            
            # 추론
            with torch.no_grad():
                logits = model(features, weather).squeeze()
                pred_prob = torch.sigmoid(logits).cpu().numpy()
            
            # 결과 가공
            pred_bin = (pred_prob > 0.5).astype(float)
            pred_ratio = (pred_bin * mask).sum() / max(mask.sum(), 1) * 100
            
            # 기상 정보 (정보 표시용) -> 가장 최근 날짜의 값만 가져옴
            last_weather = weather_seq[-1] # Normalized된 값임
            # 원래 값으로 복원하려면 WeatherProcessor에서 stats 저장 필요하지만, 
            # 여기서는 편의상 원본 엑셀을 다시 읽거나 해야 함.
            # (단순화를 위해 여기서는 raw 값을 다시 읽지 않고 0으로 처리하거나,
            # WeatherProcessor를 수정해야 하는데 복잡해지므로 일단 0으로 둡니다.
            # 정확한 기상 수치 표기를 원하면 WeatherProcessor에 get_raw_weather 메서드 추가 필요)
            
            # WeatherProcessor에서 해당 날짜의 Raw 데이터를 가져오기 위해 임시 접근
            raw_weather = {}
            if weather_proc.daily is not None:
                row = weather_proc.daily[weather_proc.daily['date'] == pd.Timestamp(date)]
                if not row.empty:
                    raw_weather = {
                        'temp': row['temp_mean'].values[0],
                        'temp_max': row['temp_max'].values[0],
                        'precip': row['precip'].values[0],
                        'solar': row['solar'].values[0]
                    }

            results.append({
                'date': date,
                'date_str': date_str,
                'rgb': data['rgb'],
                'label': data['label'],
                'actual_ratio': data['algae_ratio'],
                'pred_prob': pred_prob,
                'pred_bin': pred_bin,
                'pred_ratio': pred_ratio,
                'mask': mask,
                'ndci_mean': data['ndci_mean'],
                'ndci_map': data['ndci_map'],
                **raw_weather # 기상 정보 병합
            })
            
            if (i+1) % 10 == 0:
                print(f"  - {i+1}/{len(folders)} 처리 완료")
                
        except Exception as e:
            print(f"  [Skip] {folder.name}: {e}")
            
    if not results:
        print("결과가 없습니다.")
        return

    # 3. 분석 모듈 실행
    visualize_individual_predictions(results, RESULT_DIR)
    forecast_2025(results, RESULT_DIR)
    analyze_seasonal_patterns(results, RESULT_DIR)
    
    print("\n" + "=" * 70)
    print(f"모든 분석이 완료되었습니다.")
    print(f"결과 저장 경로: {RESULT_DIR}")
    print("=" * 70)

if __name__ == '__main__':
    analyze()