# -*- coding: utf-8 -*-
"""
매칭된 DSM/DTM으로 nDSM 계산
"""
import rasterio
import numpy as np
from PIL import Image
import os

DSM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
DTM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_matched.tif"
OUT_DIR  = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\output_matched"
os.makedirs(OUT_DIR, exist_ok=True)

print("=" * 60)
print("매칭된 영역 nDSM 분석")
print("=" * 60)

# ── 1. DSM / DTM 읽기 ────────────────────────────────────
with rasterio.open(DSM_PATH) as dsm_src:
    dsm_data = dsm_src.read(1).astype(np.float32)
    dsm_profile = dsm_src.profile
    dsm_res = dsm_src.res
    dsm_bounds = dsm_src.bounds
    dsm_nodata = dsm_src.nodata
    print(f"DSM: {dsm_src.width} x {dsm_src.height} px")
    print(f"DSM 범위: {dsm_data.min():.2f} ~ {dsm_data.max():.2f} m")

with rasterio.open(DTM_PATH) as dtm_src:
    dtm_data = dtm_src.read(1).astype(np.float32)
    dtm_nodata = dtm_src.nodata
    print(f"DTM: {dtm_src.width} x {dtm_src.height} px")
    print(f"DTM 범위: {dtm_data.min():.2f} ~ {dtm_data.max():.2f} m")

if dsm_data.shape != dtm_data.shape:
    print(f"\n❌ 오류: 크기가 다릅니다!")
    print(f"   DSM: {dsm_data.shape}")
    print(f"   DTM: {dtm_data.shape}")
    exit(1)

# ── 2. NoData 마스킹 ──────────────────────────────────────
mask = np.ones(dsm_data.shape, dtype=bool)
if dsm_nodata is not None:
    mask &= (dsm_data != dsm_nodata)
if dtm_nodata is not None:
    mask &= (dtm_data != dtm_nodata)
mask &= np.isfinite(dsm_data) & np.isfinite(dtm_data)

# ── 3. nDSM 계산 ─────────────────────────────────────────
ndsm = np.where(mask, dsm_data - dtm_data, np.nan)
ndsm = np.where(ndsm < 0, 0, ndsm)

valid = ndsm[np.isfinite(ndsm) & (ndsm > 0)]

# ── 4. 픽셀 면적 계산 ────────────────────────────────────
lat_center = (dsm_bounds.top + dsm_bounds.bottom) / 2
m_per_deg_lat = 111000
m_per_deg_lon = 111000 * np.cos(np.radians(lat_center))
pixel_h_m = abs(dsm_res[0]) * m_per_deg_lat
pixel_w_m = abs(dsm_res[1]) * m_per_deg_lon
pixel_area_m2 = pixel_h_m * pixel_w_m

print(f"\n픽셀 해상도: {pixel_w_m:.4f}m x {pixel_h_m:.4f}m")
print(f"픽셀 면적:   {pixel_area_m2:.6f} m²")

# ── 5. 분석 결과 출력 ─────────────────────────────────────
print("\n" + "=" * 60)
print("[ 퇴비 더미 체적 분석 결과 ]")
print("=" * 60)

if len(valid) > 0:
    height_min  = float(np.min(valid))
    height_max  = float(np.max(valid))
    height_mean = float(np.mean(valid))
    height_std  = float(np.std(valid))

    THRESHOLD = 0.3
    heap_mask  = ndsm >= THRESHOLD
    heap_count = np.sum(heap_mask)
    heap_area  = heap_count * pixel_area_m2
    heap_vol   = float(np.nansum(ndsm[heap_mask]) * pixel_area_m2)

    print(f"  최저 높이:      {height_min:.3f} m")
    print(f"  최고 높이:      {height_max:.3f} m")
    print(f"  평균 높이:      {height_mean:.3f} m")
    print(f"  표준편차:       {height_std:.3f} m")
    print(f"")
    print(f"  [ 퇴비 더미 (>{THRESHOLD}m 기준) ]")
    print(f"  퇴비 면적:      {heap_area:.2f} m²")
    print(f"  퇴비 추정 부피: {heap_vol:.2f} m³")
else:
    print("  ❌ 유효한 nDSM 데이터 없음")

# ── 6. nDSM 히트맵 PNG 저장 ───────────────────────────────
if len(valid) > 0:
    print("\n히트맵 PNG 저장 중...")

    vmin, vmax = 0, min(5.0, float(np.nanpercentile(ndsm[np.isfinite(ndsm)], 99)))
    norm = np.clip((ndsm - vmin) / (vmax - vmin + 1e-8), 0, 1)

    r = np.clip(norm * 2 - 0.5, 0, 1)
    g = np.clip(1 - abs(norm - 0.5) * 2, 0, 1)
    b = np.clip(1 - norm * 2, 0, 1)
    alpha = np.where(np.isfinite(ndsm) & (ndsm > 0.05), 200, 0).astype(np.uint8)

    rgb  = (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])
    img  = Image.fromarray(rgba, 'RGBA')

    out_png = os.path.join(OUT_DIR, "ndsm_matched_heatmap.png")
    img.save(out_png)
    print(f"  저장: {out_png}")

    # GeoTIFF 저장
    out_tif = os.path.join(OUT_DIR, "ndsm_matched.tif")
    profile = dsm_profile.copy()
    profile.update(dtype='float32', count=1, nodata=-9999)
    with rasterio.open(out_tif, 'w', **profile) as dst:
        out_arr = np.where(np.isfinite(ndsm), ndsm, -9999).astype(np.float32)
        dst.write(out_arr, 1)
    print(f"  저장: {out_tif}")

print("\n" + "=" * 60)
print("✅ 분석 완료!")
print("=" * 60)
