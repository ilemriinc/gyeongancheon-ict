# -*- coding: utf-8 -*-
import rasterio
import numpy as np

print("=" * 60)
print("클립된 DSM/DTM 상세 확인")
print("=" * 60)

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_mask.tif"

with rasterio.open(dsm_path) as r:
    dsm = r.read(1)
    print(f"\n[ DSM ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  NoData: {r.nodata}")
    print(f"  데이터 타입: {dsm.dtype}")
    print(f"  데이터 범위: {dsm.min():.3f} ~ {dsm.max():.3f}")
    print(f"  유니크 값 개수: {len(np.unique(dsm))}")
    print(f"  NaN 개수: {np.isnan(dsm).sum()}")
    print(f"  Inf 개수: {np.isinf(dsm).sum()}")
    if r.nodata is not None:
        print(f"  NoData 픽셀 개수: {(dsm == r.nodata).sum()}")
    print(f"  전체 픽셀 개수: {dsm.size}")

with rasterio.open(dtm_path) as r:
    dtm = r.read(1)
    print(f"\n[ DTM ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  NoData: {r.nodata}")
    print(f"  데이터 타입: {dtm.dtype}")
    print(f"  데이터 범위: {dtm.min():.3f} ~ {dtm.max():.3f}")
    print(f"  유니크 값 개수: {len(np.unique(dtm))}")
    print(f"  NaN 개수: {np.isnan(dtm).sum()}")
    print(f"  Inf 개수: {np.isinf(dtm).sum()}")
    if r.nodata is not None:
        print(f"  NoData 픽셀 개수: {(dtm == r.nodata).sum()}")
    print(f"  전체 픽셀 개수: {dtm.size}")

print(f"\n[ nDSM 계산 테스트 ]")
ndsm = dsm - dtm
print(f"  nDSM 범위: {ndsm.min():.3f} ~ {ndsm.max():.3f}")
print(f"  nDSM > 0 픽셀 개수: {(ndsm > 0).sum()}")
print(f"  nDSM > 0.3 픽셀 개수: {(ndsm > 0.3).sum()}")

print("\n" + "=" * 60)
