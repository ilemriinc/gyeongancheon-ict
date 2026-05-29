# -*- coding: utf-8 -*-
import rasterio

dsm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dsm_mask.tif"
dtm_path = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\dtm_mask.tif"

with rasterio.open(dsm_path) as r:
    print(f"DSM: {r.width} x {r.height} px")
    
with rasterio.open(dtm_path) as r:
    print(f"DTM: {r.width} x {r.height} px")
