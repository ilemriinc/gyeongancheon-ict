# -*- coding: utf-8 -*-
import rasterio
import numpy as np

files = [
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dsm.tif",
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dtm.tif",
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\RGB\-2026-4-1-dsm.tif",
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\RGB\-2026-4-1-dtm.tif",
]

for path in files:
    print("=" * 60)
    print(path.split("\\")[-3] + "/" + path.split("\\")[-1])
    try:
        with rasterio.open(path) as r:
            data = r.read(1)
            nodata = r.nodata
            valid = data[data != nodata] if nodata is not None else data.flatten()
            print(f"  해상도(m): {r.res}")
            print(f"  크기:      {r.width} x {r.height} px")
            print(f"  CRS:       {r.crs}")
            print(f"  최소 고도: {np.min(valid):.3f} m")
            print(f"  최대 고도: {np.max(valid):.3f} m")
            print(f"  평균 고도: {np.mean(valid):.3f} m")
    except Exception as e:
        print(f"  오류: {e}")

print("=" * 60)
print("완료!")
