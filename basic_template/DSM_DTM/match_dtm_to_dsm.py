# -*- coding: utf-8 -*-
"""
DTM을 DSM 크기에 맞춰서 리샘플링
"""
import rasterio
from rasterio.warp import reproject, Resampling
import numpy as np

DSM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
DTM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_mask.tif"
OUT_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_mask_matched.tif"

print("DTM을 DSM 크기에 맞춰서 리샘플링...")

# DSM 기준 정보 읽기
with rasterio.open(DSM_PATH) as dsm_src:
    dsm_profile = dsm_src.profile.copy()
    dsm_shape = (dsm_src.height, dsm_src.width)
    dsm_transform = dsm_src.transform
    dsm_crs = dsm_src.crs
    
    print(f"DSM 기준: {dsm_src.width} x {dsm_src.height} px")

# DTM 리샘플링
with rasterio.open(DTM_PATH) as dtm_src:
    print(f"DTM 원본: {dtm_src.width} x {dtm_src.height} px")
    
    # 빈 배열 생성
    dtm_matched = np.empty(dsm_shape, dtype=np.float32)
    
    # 리샘플링
    reproject(
        source=rasterio.band(dtm_src, 1),
        destination=dtm_matched,
        src_transform=dtm_src.transform,
        src_crs=dtm_src.crs,
        dst_transform=dsm_transform,
        dst_crs=dsm_crs,
        resampling=Resampling.bilinear
    )
    
    # NoData 처리
    dtm_nodata = dtm_src.nodata
    if dtm_nodata is not None:
        dtm_matched[dtm_matched == dtm_nodata] = -9999

# 저장
with rasterio.open(OUT_PATH, 'w', **dsm_profile) as dst:
    dst.write(dtm_matched, 1)

print(f"✅ 저장 완료: {OUT_PATH}")
print(f"   크기: {dsm_shape[1]} x {dsm_shape[0]} px (DSM과 동일)")
