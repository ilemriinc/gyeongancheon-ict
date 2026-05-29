# -*- coding: utf-8 -*-
import rasterio
import numpy as np

print("=" * 60)
print("새로 클립된 파일 확인")
print("=" * 60)

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_clipped_final.tif"

with rasterio.open(dsm_path) as r:
    dsm = r.read(1)
    print(f"\n[ dsm_mask.tif ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  NoData 제외 범위: {dsm[dsm != -9999].min():.3f} ~ {dsm[dsm != -9999].max():.3f} m")
    print(f"  NoData 제외 평균: {dsm[dsm != -9999].mean():.3f} m")

with rasterio.open(dtm_path) as r:
    dtm = r.read(1)
    print(f"\n[ dtm_clipped_final.tif ]")
    print(f"  크기: {r.width} x {r.height}")
    print(f"  NoData 제외 범위: {dtm[dtm != -9999].min():.3f} ~ {dtm[dtm != -9999].max():.3f} m")
    print(f"  NoData 제외 평균: {dtm[dtm != -9999].mean():.3f} m")

print(f"\n[ 차이 확인 ]")
valid_dsm = dsm[dsm != -9999]
valid_dtm = dtm[dtm != -9999]

if len(valid_dsm) > 0 and len(valid_dtm) > 0:
    min_len = min(len(valid_dsm), len(valid_dtm))
    diff = valid_dsm[:min_len] - valid_dtm[:min_len]
    print(f"  차이 범위: {diff.min():.3f} ~ {diff.max():.3f} m")
    print(f"  차이 평균: {diff.mean():.3f} m")
    
    if abs(diff.max()) < 0.01:
        print("\n❌ 두 파일이 여전히 동일합니다!")
    else:
        print("\n✅ 성공! 두 파일이 다릅니다!")
        print("   이제 체적 계산 가능합니다!")

print("=" * 60)
