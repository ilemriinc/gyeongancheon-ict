import rasterio
import numpy as np

# 파일 경로
dsm_path = './soil_dem/dsm.tif'
dtm_path = './soil_dem/dtm.tif'
output_path = './soil_dem/ndsm_filtered.tif'  # 결과 파일명 바꿔도 좋아요

# DSM과 DTM 열기
# with rasterio.open(dsm_path) as dsm_src, rasterio.open(dtm_path) as dtm_src:
#     dsm = dsm_src.read(1).astype('float32')
#     dtm = dtm_src.read(1).astype('float32')

#     # NoData 값 처리 (둘 중 하나라도 NoData면 결과도 NoData)
#     dsm[dsm == dsm_src.nodata] = np.nan
#     dtm[dtm == dtm_src.nodata] = np.nan

#     # 차이 계산 (nDSM = DSM - DTM)
#     ndsm = dsm - dtm

#     # 0.02 미만 값은 NoData(-9999) 처리
#     ndsm[(ndsm < 0.013) | (np.isnan(ndsm))] = -9999

#     # 결과 저장
#     profile = dsm_src.profile
#     profile.update(dtype=rasterio.float32, nodata=-9999)

#     with rasterio.open(output_path, 'w', **profile) as dst:
#         dst.write(ndsm, 1)

# print(f"✅ nDSM 0.02 이상 필터링 완료: {output_path}")
# DSM과 DTM 열기
with rasterio.open(dsm_path) as dsm_src, rasterio.open(dtm_path) as dtm_src:
    dsm = dsm_src.read(1).astype('float32')
    dtm = dtm_src.read(1).astype('float32')

    # NoData 값 처리 (둘 중 하나라도 NoData면 결과도 NoData)
    dsm[dsm == dsm_src.nodata] = np.nan
    dtm[dtm == dtm_src.nodata] = np.nan

    # 차이 계산 (nDSM = DSM - DTM)
    ndsm = dsm - dtm

    # NaN을 다시 NoData로 대체
    ndsm[np.isnan(ndsm)] = -9999

    # 결과 저장
    profile = dsm_src.profile
    profile.update(dtype=rasterio.float32, nodata=-9999)

    with rasterio.open(output_path, 'w', **profile) as dst:
        dst.write(ndsm, 1)

print(f"✅ nDSM 계산 완료: {output_path}")