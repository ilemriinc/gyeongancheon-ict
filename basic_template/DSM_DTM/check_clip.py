# -*- coding: utf-8 -*-
import rasterio
import numpy as np

files = [
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\-2026-4-1-dsm.tif",
    r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif",
]

for path in files:
    print("=" * 60)
    print(path.split("\\")[-1])
    with rasterio.open(path) as r:
        data = r.read(1)
        print(f"  크기:     {r.width} x {r.height} px")
        print(f"  해상도:   {r.res}")
        print(f"  Bounds:   {r.bounds}")
        print(f"  NoData:   {r.nodata}")
        print(f"  데이터:   min={np.min(data):.2f}, max={np.max(data):.2f}")
