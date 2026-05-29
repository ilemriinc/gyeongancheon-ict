# -*- coding: utf-8 -*-
"""
QGIS에서 사용할 클립 가이드
output/ndsm_outline.shp를 마스크로 사용해서 DSM/DTM 클립
"""
import subprocess
import os

# GDAL 명령어로 클립 (QGIS 없이도 가능)
base = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1"
mask = os.path.join(base, "output", "ndsm_outline.shp")
dsm_in = os.path.join(base, "-2026-4-1-dsm.tif")
dtm_in = os.path.join(base, "-2026-4-1-dtm.tif")
dsm_out = os.path.join(base, "dsm_clipped.tif")
dtm_out = os.path.join(base, "dtm_clipped.tif")

print("=" * 60)
print("GDAL로 DSM/DTM 클립")
print("=" * 60)

# DSM 클립
cmd_dsm = [
    "gdalwarp",
    "-cutline", mask,
    "-crop_to_cutline",
    "-dstnodata", "-9999",
    dsm_in,
    dsm_out
]

# DTM 클립
cmd_dtm = [
    "gdalwarp",
    "-cutline", mask,
    "-crop_to_cutline",
    "-dstnodata", "-9999",
    dtm_in,
    dtm_out
]

print("\nDSM 클립 중...")
try:
    subprocess.run(cmd_dsm, check=True)
    print(f"✓ 완료: {dsm_out}")
except Exception as e:
    print(f"✗ 실패: {e}")
    print("→ QGIS에서 수동으로 클립하세요:")
    print(f"   Raster → Extraction → Clip Raster by Mask Layer")
    print(f"   Input: {dsm_in}")
    print(f"   Mask:  {mask}")

print("\nDTM 클립 중...")
try:
    subprocess.run(cmd_dtm, check=True)
    print(f"✓ 완료: {dtm_out}")
except Exception as e:
    print(f"✗ 실패: {e}")

print("\n" + "=" * 60)
print("완료! QGIS에서 확인하세요.")
