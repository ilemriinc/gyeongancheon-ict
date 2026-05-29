import time
import sys
import traceback
from pathlib import Path

# ============================================================
# 주남저수지 녹조 예측 시스템 V2
# Chl-a 농도 회귀 모델 버전
# 
# 변환식: Chl-a = 14.039 + 86.115×NDCI + 194.325×NDCI²
# ============================================================

try:
    from train_v2 import train, OUTPUT_DIR
    from analysis_v2 import analyze
except ImportError as e:
    print(f"[오류] 필요한 모듈을 찾을 수 없습니다: {e}")
    print("model_v2.py, data_utils_v2.py, train_v2.py, analysis_v2.py 파일들이 모두 같은 폴더에 있는지 확인해주세요.")
    sys.exit(1)


def run_pipeline():
    """
    전체 파이프라인 실행:
    1. 데이터 로드 및 Chl-a 회귀 모델 학습
    2. 예측 수행 및 결과 분석
    """
    start_time = time.time()
    
    print("=" * 80)
    print("   주남저수지 녹조 예측 시스템 V2 - Chl-a 농도 회귀 모델")
    print("=" * 80)
    print(f"변환식: Chl-a = 14.039 + 86.115×NDCI + 194.325×NDCI²")
    print(f"시작 시간: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 80)

    # ---------------------------------------------------------
    # 1단계: 모델 학습
    # ---------------------------------------------------------
    print("\n[Step 1/2] Chl-a 회귀 모델 학습 시작...")
    try:
        train()
        print("\n>> 모델 학습 완료!")
        
    except Exception as e:
        print(f"\n[오류] 학습 중 치명적인 오류가 발생했습니다:")
        traceback.print_exc()
        sys.exit(1)

    # ---------------------------------------------------------
    # 2단계: 결과 분석 및 시각화
    # ---------------------------------------------------------
    print("\n" + "-" * 80)
    print("[Step 2/2] 분석 및 시각화 시작...")
    try:
        analyze()
        print("\n>> 분석 완료!")
        
    except Exception as e:
        print(f"\n[오류] 분석 중 치명적인 오류가 발생했습니다:")
        traceback.print_exc()
        sys.exit(1)

    # ---------------------------------------------------------
    # 완료
    # ---------------------------------------------------------
    elapsed_time = time.time() - start_time
    hours, rem = divmod(elapsed_time, 3600)
    minutes, seconds = divmod(rem, 60)
    
    print("\n" + "=" * 80)
    print(f"   모든 작업이 성공적으로 완료되었습니다.")
    print(f"   소요 시간: {int(hours)}시간 {int(minutes)}분 {seconds:.1f}초")
    print(f"   결과 경로: {OUTPUT_DIR}")
    print("=" * 80)
    print("\n[출력 파일 안내]")
    print(f"  - 모델: {OUTPUT_DIR}/models/best_model.pth")
    print(f"  - 학습곡선: {OUTPUT_DIR}/training_curves.png")
    print(f"  - 개별예측: {OUTPUT_DIR}/상세분석_결과/1_개별예측_Chla/")
    print(f"  - 2025예보: {OUTPUT_DIR}/상세분석_결과/2_2025예보_Chla/")
    print(f"  - 성능분석: {OUTPUT_DIR}/상세분석_결과/3_성능분석/")
    print(f"  - 결과CSV: {OUTPUT_DIR}/상세분석_결과/prediction_results.csv")


if __name__ == '__main__':
    run_pipeline()
