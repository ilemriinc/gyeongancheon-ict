# -*- coding: utf-8 -*-
import rasterio
import numpy as np

print("=" * 60)
print("클립된 파일 상세 확인")
print("=" * 60)

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_mask.tif"

with rasterio.open(dsm_path) as r:
    dsm = r.read(1)
    print(f"\n[ dsm_mask.tif ]")
    print(f"  NoData 제외한 범위: {dsm[dsm != -9999].min():.3f} ~ {dsm[dsm != -9999].max():.3f} m")
    print(f"  NoData 제외한 평균: {dsm[dsm != -9999].mean():.3f} m")

with rasterio.open(dtm_path) as r:
    dtm = r.read(1)
    print(f"\n[ dtm_mask.tif ]")
    print(f"  NoData 제외한 범위: {dtm[dtm != -9999].min():.3f} ~ {dtm[dtm != -9999].max():.3f} m")
    print(f"  NoData 제외한 평균: {dtm[dtm != -9999].mean():.3f} m")

print(f"\n[ 차이 확인 ]")
valid_dsm = dsm[dsm != -9999]
valid_dtm = dtm[dtm != -9999]

if len(valid_dsm) > 0 and len(valid_dtm) > 0:
    diff = valid_dsm - valid_dtm[:len(valid_dsm)]  # 크기 맞춤
    print(f"  차이 범위: {diff.min():.3f} ~ {diff.max():.3f} m")
    print(f"  차이 평균: {diff.mean():.3f} m")
    
    if abs(diff.max()) < 0.01:
        print("\n❌ 두 파일이 거의 동일합니다!")
        print("   QGIS에서 DTM이 아니라 DSM을 두 번 클립했습니다!")
    else:
        print("\n✅ 두 파일이 다릅니다!")

print("=" * 60)
