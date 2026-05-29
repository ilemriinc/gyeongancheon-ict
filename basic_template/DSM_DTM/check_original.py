# -*- coding: utf-8 -*-
import rasterio
import numpy as np

print("=" * 60)
print("원본 DSM/DTM 파일 확인")
print("=" * 60)

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dsm.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dtm.tif"

with rasterio.open(dsm_path) as r:
    dsm = r.read(1)
    print(f"\n[ 원본 DSM ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  데이터 범위: {dsm.min():.3f} ~ {dsm.max():.3f} m")
    print(f"  평균: {dsm.mean():.3f} m")

with rasterio.open(dtm_path) as r:
    dtm = r.read(1)
    print(f"\n[ 원본 DTM ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  데이터 범위: {dtm.min():.3f} ~ {dtm.max():.3f} m")
    print(f"  평균: {dtm.mean():.3f} m")

print(f"\n[ 원본 nDSM 테스트 (같은 크기 영역만) ]")
# 크기 맞추기
min_h = min(dsm.shape[0], dtm.shape[0])
min_w = min(dsm.shape[1], dtm.shape[1])
ndsm_test = dsm[:min_h, :min_w] - dtm[:min_h, :min_w]
print(f"  nDSM 범위: {ndsm_test.min():.3f} ~ {ndsm_test.max():.3f} m")
print(f"  nDSM 평균: {ndsm_test.mean():.3f} m")

if ndsm_test.max() > 0.5:
    print("\n✅ 원본 파일은 정상입니다! (DSM과 DTM이 다름)")
else:
    print("\n❌ 원본 파일에 문제가 있습니다! (DSM과 DTM이 거의 같음)")

print("=" * 60)
