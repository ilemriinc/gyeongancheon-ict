from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parent
NDSM_PATH = ROOT / "DSM_DTM" / "Manure#1" / "L1" / "output" / "ndsm.tif"
OUT_DIR = NDSM_PATH.parent
OUT_SHP = OUT_DIR / "ndsm_outline.shp"
OUT_GEOJSON = OUT_DIR / "ndsm_outline.geojson"
FRONTEND_GEOJSON = ROOT / "frontend" / "public" / "geojson" / "yajeok_ndsm_outline_7.geojson"

THRESHOLD_M = 0.3
MIN_AREA_M2 = 1.0
METRIC_CRS = "EPSG:5186"


def polygonize_ndsm(ndsm_path: Path) -> gpd.GeoDataFrame:
    with rasterio.open(ndsm_path) as src:
        image = src.read(1).astype("float32")
        transform = src.transform
        crs = src.crs
        nodata = src.nodata

    valid = np.isfinite(image)
    if nodata is not None:
        valid &= image != nodata

    heap_mask = valid & (image >= THRESHOLD_M)
    mask_uint8 = heap_mask.astype("uint8")

    records = []
    for geom, value in shapes(mask_uint8, mask=heap_mask, transform=transform):
        if value != 1:
            continue
        records.append({"geometry": shape(geom), "threshold_m": THRESHOLD_M})

    if not records:
        return gpd.GeoDataFrame(columns=["threshold_m", "area_m2", "geometry"], geometry="geometry", crs=crs)

    gdf = gpd.GeoDataFrame(records, geometry="geometry", crs=crs)

    metric = gdf.to_crs(METRIC_CRS)
    gdf["area_m2"] = metric.geometry.area
    gdf = gdf[gdf["area_m2"] >= MIN_AREA_M2].copy()

    if gdf.empty:
        return gdf

    # Merge neighboring raster cells into a clean compost footprint layer.
    dissolved_metric = gdf.to_crs(METRIC_CRS).dissolve()
    area_m2 = float(dissolved_metric.geometry.area.sum())
    dissolved = dissolved_metric.to_crs(crs)
    dissolved["threshold_m"] = THRESHOLD_M
    dissolved["area_m2"] = area_m2
    return dissolved[["threshold_m", "area_m2", "geometry"]]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FRONTEND_GEOJSON.parent.mkdir(parents=True, exist_ok=True)

    gdf = polygonize_ndsm(NDSM_PATH)
    if gdf.empty:
        print("No compost outline was found.")
        return

    gdf.to_file(OUT_SHP, encoding="utf-8")
    gdf.to_crs("EPSG:4326").to_file(OUT_GEOJSON, driver="GeoJSON", encoding="utf-8")
    gdf.to_crs("EPSG:4326").to_file(FRONTEND_GEOJSON, driver="GeoJSON", encoding="utf-8")

    print(f"Threshold: {THRESHOLD_M} m")
    print(f"Minimum area: {MIN_AREA_M2} m2")
    print(f"Polygon count: {len(gdf)}")
    print(f"Area total: {gdf['area_m2'].sum():.2f} m2")
    print(f"Saved SHP: {OUT_SHP}")
    print(f"Saved GeoJSON: {OUT_GEOJSON}")
    print(f"Saved frontend GeoJSON: {FRONTEND_GEOJSON}")


if __name__ == "__main__":
    main()
