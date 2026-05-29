import time
import sys
import traceback
from pathlib import Path

# 모듈 Import (같은 폴더에 위치해야 함)
try:
    from train import train
    from analysis import analyze
    from train import OUTPUT_DIR  # 결과 저장 경로 확인용
except ImportError as e:
    print(f"[오류] 필요한 모듈을 찾을 수 없습니다: {e}")
    print("model.py, data_utils.py, train.py, analysis.py 파일들이 모두 같은 폴더에 있는지 확인해주세요.")
    sys.exit(1)

def run_pipeline():
    """
    전체 파이프라인 실행:
    1. 데이터 로드 및 모델 학습 (Train)
    2. 예측 수행 및 결과 분석 (Analyze)
    """
    start_time = time.time()
    
    print("=" * 80)
    print("   주남저수지 녹조 예측 시스템 - 전체 파이프라인 시작")
    print("=" * 80)
    print(f"시작 시간: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 80)

    # ---------------------------------------------------------
    # 1단계: 모델 학습
    # ---------------------------------------------------------
    print("\n[Step 1/2] 모델 학습 시작...")
    try:
        # train.py의 train() 함수 실행
        train()
        print("\n>> 모델 학습 완료! 모델 파일이 저장되었습니다.")
        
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
        # analysis.py의 analyze() 함수 실행
        analyze()
        print("\n>> 분석 완료! 결과 리포트와 이미지가 생성되었습니다.")
        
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

if __name__ == '__main__':
    run_pipeline()