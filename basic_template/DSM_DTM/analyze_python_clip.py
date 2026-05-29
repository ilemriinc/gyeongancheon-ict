# -*- coding: utf-8 -*-
"""
Python으로 DSM/DTM 직접 클립하고 nDSM 계산
"""
import rasterio
from rasterio.windows import from_bounds
from rasterio.mask import mask
import numpy as np
from PIL import Image
import os
import json

# 범위 (QGIS에서 확인한 dsm_mask 범위)
xmin, ymin = 127.3053916939999937, 37.4535458220000024
xmax, ymax = 127.3054538030000060, 37.4536152100000024

DSM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dsm.tif"
DTM_PATH = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dtm.tif"
OUT_DIR  = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\output_python"
os.makedirs(OUT_DIR, exist_ok=True)

print("=" * 60)
print("Python으로 DSM/DTM 클립 및 nDSM 계산")
print("=" * 60)

# ── 1. DSM 클립 ──────────────────────────────────────────
print("\n[ DSM 클립 ]")
with rasterio.open(DSM_PATH) as src:
    window = from_bounds(xmin, ymin, xmax, ymax, src.transform)
    dsm_data = src.read(1, window=window)
    
    # 클립된 영역의 transform 계산
    clip_transform = src.window_transform(window)
    clip_profile = src.profile.copy()
    clip_profile.update({
        'height': dsm_data.shape[0],
        'width': dsm_data.shape[1],
        'transform': clip_transform
    })
    
print(f"  크기: {dsm_data.shape[1]} x {dsm_data.shape[0]} px")

# ── 2. DTM 클립 ──────────────────────────────────────────
print("\n[ DTM 클립 ]")
with rasterio.open(DTM_PATH) as src:
    window = from_bounds(xmin, ymin, xmax, ymax, src.transform)
    dtm_data = src.read(1, window=window)
    
print(f"  크기: {dtm_data.shape[1]} x {dtm_data.shape[0]} px")

# 크기 맞추기 (DSM과 DTM 크기가 1픽셀 차이날 수 있음)
min_h = min(dsm_data.shape[0], dtm_data.shape[0])
min_w = min(dsm_data.shape[1], dtm_data.shape[1])
dsm_data = dsm_data[:min_h, :min_w]
dtm_data = dtm_data[:min_h, :min_w]

print(f"\n조정된 크기: {min_w} x {min_h} px")

# ── 3. NoData 마스킹 ──────────────────────────────────────
mask_valid = (dsm_data != -9999) & (dtm_data != -9999)
mask_valid &= np.isfinite(dsm_data) & np.isfinite(dtm_data)

# ── 4. nDSM 계산 ─────────────────────────────────────────
ndsm = np.where(mask_valid, dsm_data - dtm_data, np.nan)
ndsm = np.where(ndsm < 0, 0, ndsm)

valid = ndsm[np.isfinite(ndsm) & (ndsm > 0)]

# ── 5. 픽셀 면적 계산 ────────────────────────────────────
lat_center = (ymin + ymax) / 2
m_per_deg_lat = 111000
m_per_deg_lon = 111000 * np.cos(np.radians(lat_center))

# transform에서 픽셀 크기 추출
pixel_h_deg = abs(clip_transform[4])
pixel_w_deg = abs(clip_transform[0])
pixel_h_m = pixel_h_deg * m_per_deg_lat
pixel_w_m = pixel_w_deg * m_per_deg_lon
pixel_area_m2 = pixel_h_m * pixel_w_m

print(f"\n픽셀 해상도: {pixel_w_m:.4f}m x {pixel_h_m:.4f}m")
print(f"픽셀 면적:   {pixel_area_m2:.6f} m²")

# ── 6. 분석 결과 출력 ─────────────────────────────────────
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
    
    # JSON 저장
    result = {
        "최고높이_m": round(height_max, 2),
        "평균높이_m": round(height_mean, 2),
        "면적_m2": round(heap_area, 2),
        "부피_m3": round(heap_vol, 2),
        "threshold_m": THRESHOLD
    }
    
    with open(os.path.join(OUT_DIR, "analysis_result.json"), 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
else:
    print("  ❌ 유효한 nDSM 데이터 없음")

# ── 7. nDSM 히트맵 PNG 저장 ───────────────────────────────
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

    out_png = os.path.join(OUT_DIR, "ndsm_heatmap.png")
    img.save(out_png)
    print(f"  저장: {out_png}")

    # GeoTIFF 저장
    out_tif = os.path.join(OUT_DIR, "ndsm.tif")
    out_profile = clip_profile.copy()
    out_profile.update(dtype='float32', count=1, nodata=-9999)
    with rasterio.open(out_tif, 'w', **out_profile) as dst:
        out_arr = np.where(np.isfinite(ndsm), ndsm, -9999).astype(np.float32)
        dst.write(out_arr, 1)
    print(f"  저장: {out_tif}")

print("\n" + "=" * 60)
print("✅ 분석 완료!")
print("=" * 60)
