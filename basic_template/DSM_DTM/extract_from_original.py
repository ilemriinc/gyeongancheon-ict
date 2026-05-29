# -*- coding: utf-8 -*-
"""
원본 DTM에서 DSM과 같은 범위를 추출해서 비교
"""
import rasterio
from rasterio.windows import from_bounds
import numpy as np

print("=" * 60)
print("원본 파일에서 직접 범위 추출")
print("=" * 60)

# DSM 클립 범위
xmin, ymin = 127.3053916939999937, 37.4535458220000024
xmax, ymax = 127.3054538030000060, 37.4536152100000024

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dsm.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dtm.tif"

# DSM에서 추출
print("\n[ 원본 DSM에서 범위 추출 ]")
with rasterio.open(dsm_path) as src:
    window = from_bounds(xmin, ymin, xmax, ymax, src.transform)
    dsm_clip = src.read(1, window=window)
    valid_dsm = dsm_clip[dsm_clip != -9999]
    print(f"  크기: {dsm_clip.shape}")
    if len(valid_dsm) > 0:
        print(f"  범위: {valid_dsm.min():.3f} ~ {valid_dsm.max():.3f} m")
        print(f"  평균: {valid_dsm.mean():.3f} m")

# DTM에서 추출
print("\n[ 원본 DTM에서 범위 추출 ]")
with rasterio.open(dtm_path) as src:
    window = from_bounds(xmin, ymin, xmax, ymax, src.transform)
    dtm_clip = src.read(1, window=window)
    valid_dtm = dtm_clip[dtm_clip != -9999]
    print(f"  크기: {dtm_clip.shape}")
    if len(valid_dtm) > 0:
        print(f"  범위: {valid_dtm.min():.3f} ~ {valid_dtm.max():.3f} m")
        print(f"  평균: {valid_dtm.mean():.3f} m")

# 비교
print("\n[ nDSM 계산 ]")
if len(valid_dsm) > 0 and len(valid_dtm) > 0:
    # 크기 맞추기
    min_h = min(dsm_clip.shape[0], dtm_clip.shape[0])
    min_w = min(dsm_clip.shape[1], dtm_clip.shape[1])
    
    dsm_region = dsm_clip[:min_h, :min_w]
    dtm_region = dtm_clip[:min_h, :min_w]
    
    # NoData 제외하고 계산
    mask = (dsm_region != -9999) & (dtm_region != -9999)
    ndsm = np.where(mask, dsm_region - dtm_region, np.nan)
    
    valid_ndsm = ndsm[np.isfinite(ndsm)]
    if len(valid_ndsm) > 0:
        print(f"  nDSM 범위: {valid_ndsm.min():.3f} ~ {valid_ndsm.max():.3f} m")
        print(f"  nDSM 평균: {valid_ndsm.mean():.3f} m")
        print(f"  nDSM > 0.3m 픽셀: {(valid_ndsm > 0.3).sum()}")
        
        if valid_ndsm.max() > 0.5:
            print("\n✅ 원본에서는 차이가 있습니다!")
            print("   → QGIS 클립 과정에 문제가 있습니다.")
        else:
            print("\n⚠️ 원본 파일의 이 범위에서도 DSM≈DTM 입니다.")
            print("   → 퇴비 더미가 없거나 다른 범위를 선택해야 합니다.")

print("=" * 60)
