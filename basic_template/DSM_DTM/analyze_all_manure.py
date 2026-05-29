from pathlib import Path
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.warp import reproject, transform_bounds
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[1]
DSM_DTM_DIR = ROOT / "DSM_DTM"
YAJEOK_GEOJSON = ROOT / "frontend" / "public" / "geojson" / "야적퇴비.geojson"
FRONTEND_OUTLINES = ROOT / "frontend" / "public" / "geojson" / "yajeok_ndsm_outlines.geojson"

THRESHOLD_M = 0.3
MIN_AREA_M2 = 1.0
METRIC_CRS = "EPSG:5186"
NODATA = -9999.0

ANALYSIS_KEYS = [
    "분석가능",
    "분석상태",
    "최고높이_m",
    "평균높이_m",
    "면적_m2",
    "부피_m3",
    "분석범위",
    "threshold_m",
    "outline_geojson",
]


def find_pair(l1_dir: Path) -> tuple[Path | None, Path | None, str]:
    mask_dsm = l1_dir / "dsm_mask.tif"
    mask_dtm = l1_dir / "dtm_mask.tif"
    if mask_dsm.exists() and mask_dtm.exists():
        return mask_dsm, mask_dtm, "mask"

    dsm_files = sorted(
        p for p in l1_dir.glob("*dsm.tif")
        if "mask" not in p.name.lower()
    )
    dtm_files = sorted(
        p for p in l1_dir.glob("*dtm.tif")
        if "mask" not in p.name.lower()
    )
    return (
        dsm_files[0] if dsm_files else None,
        dtm_files[0] if dtm_files else None,
        "l1",
    )


def pixel_area_m2(src: rasterio.DatasetReader) -> float:
    if src.crs and src.crs.is_projected:
        return abs(src.transform.a * src.transform.e)

    bounds = src.bounds
    lat_center = (bounds.top + bounds.bottom) / 2
    m_per_deg_lat = 111000
    m_per_deg_lon = 111000 * np.cos(np.radians(lat_center))
    pixel_w_m = abs(src.res[0]) * m_per_deg_lon
    pixel_h_m = abs(src.res[1]) * m_per_deg_lat
    return float(pixel_w_m * pixel_h_m)


def bounds_4326(src: rasterio.DatasetReader) -> tuple[float, float, float, float]:
    bounds = src.bounds
    if str(src.crs) == "EPSG:4326":
        return bounds.left, bounds.bottom, bounds.right, bounds.top
    return transform_bounds(src.crs, "EPSG:4326", bounds.left, bounds.bottom, bounds.right, bounds.top, densify_pts=21)


def load_yajeok_points() -> tuple[dict, list[dict]]:
    data = json.loads(YAJEOK_GEOJSON.read_text(encoding="utf-8"))
    points = []
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        coords = feature.get("geometry", {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        points.append({
            "id": props.get("id"),
            "lon": coords[0],
            "lat": coords[1],
            "feature": feature,
        })
    return data, points


def match_yajeok_id(bounds: tuple[float, float, float, float], points: list[dict]) -> int | None:
    west, south, east, north = bounds
    inside = [
        point for point in points
        if west <= point["lon"] <= east and south <= point["lat"] <= north
    ]
    if len(inside) == 1:
        return inside[0]["id"]
    if len(inside) > 1:
        center_lon = (west + east) / 2
        center_lat = (south + north) / 2
        inside.sort(key=lambda p: (p["lon"] - center_lon) ** 2 + (p["lat"] - center_lat) ** 2)
        return inside[0]["id"]
    return None


def calculate_ndsm(dsm_path: Path, dtm_path: Path, out_dir: Path) -> tuple[Path, dict, tuple[float, float, float, float]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_tif = out_dir / "ndsm.tif"

    with rasterio.open(dsm_path) as dsm_src:
        dsm = dsm_src.read(1).astype("float32")
        dsm_profile = dsm_src.profile.copy()
        dsm_transform = dsm_src.transform
        dsm_crs = dsm_src.crs
        dsm_nodata = dsm_src.nodata
        area_m2 = pixel_area_m2(dsm_src)
        b4326 = bounds_4326(dsm_src)

        with rasterio.open(dtm_path) as dtm_src:
            dtm = np.empty(dsm.shape, dtype="float32")
            reproject(
                source=rasterio.band(dtm_src, 1),
                destination=dtm,
                src_transform=dtm_src.transform,
                src_crs=dtm_src.crs,
                dst_transform=dsm_transform,
                dst_crs=dsm_crs,
                resampling=Resampling.bilinear,
            )
            dtm_nodata = dtm_src.nodata

    valid = np.isfinite(dsm) & np.isfinite(dtm)
    if dsm_nodata is not None:
        valid &= dsm != dsm_nodata
    if dtm_nodata is not None:
        valid &= dtm != dtm_nodata

    ndsm = np.where(valid, dsm - dtm, np.nan)
    ndsm = np.where(ndsm < 0, 0, ndsm)
    heap_mask = np.isfinite(ndsm) & (ndsm >= THRESHOLD_M)
    heap_values = ndsm[heap_mask]

    if heap_values.size:
        stats = {
            "threshold_m": THRESHOLD_M,
            "최고높이_m": round(float(np.max(heap_values)), 2),
            "평균높이_m": round(float(np.mean(heap_values)), 2),
            "면적_m2": round(float(np.sum(heap_mask) * area_m2), 2),
            "부피_m3": round(float(np.nansum(heap_values) * area_m2), 2),
            "픽셀수": int(np.sum(heap_mask)),
        }
    else:
        stats = {
            "threshold_m": THRESHOLD_M,
            "최고높이_m": None,
            "평균높이_m": None,
            "면적_m2": 0.0,
            "부피_m3": 0.0,
            "픽셀수": 0,
        }

    profile = dsm_profile
    profile.update(dtype="float32", count=1, nodata=NODATA)
    out_arr = np.where(np.isfinite(ndsm), ndsm, NODATA).astype("float32")
    try:
        with rasterio.open(out_tif, "w", **profile) as dst:
            dst.write(out_arr, 1)
    except Exception as exc:
        if not out_tif.exists():
            raise
        print(f"  warning: could not overwrite {out_tif.name}; using existing file. ({exc})")

    return out_tif, stats, b4326


def polygonize_ndsm(ndsm_path: Path, out_dir: Path, yajeok_id: int | None) -> gpd.GeoDataFrame:
    with rasterio.open(ndsm_path) as src:
        image = src.read(1).astype("float32")
        transform = src.transform
        crs = src.crs
        nodata = src.nodata

    valid = np.isfinite(image)
    if nodata is not None:
        valid &= image != nodata

    heap_mask = valid & (image >= THRESHOLD_M)
    records = []
    for geom, value in shapes(heap_mask.astype("uint8"), mask=heap_mask, transform=transform):
        if value != 1:
            continue
        records.append({"geometry": shape(geom), "threshold_m": THRESHOLD_M})

    columns = ["yajeok_id", "threshold_m", "area_m2", "geometry"]
    if not records:
        return gpd.GeoDataFrame(columns=columns, geometry="geometry", crs=crs)

    gdf = gpd.GeoDataFrame(records, geometry="geometry", crs=crs)
    metric = gdf.to_crs(METRIC_CRS)
    gdf["area_m2"] = metric.geometry.area
    gdf = gdf[gdf["area_m2"] >= MIN_AREA_M2].copy()
    if gdf.empty:
        return gpd.GeoDataFrame(columns=columns, geometry="geometry", crs=crs)

    dissolved_metric = gdf.to_crs(METRIC_CRS).dissolve()
    area_m2 = float(dissolved_metric.geometry.area.sum())
    dissolved = dissolved_metric.to_crs(crs)
    dissolved["yajeok_id"] = yajeok_id
    dissolved["threshold_m"] = THRESHOLD_M
    dissolved["area_m2"] = area_m2
    result = dissolved[columns]

    try:
        result.to_file(out_dir / "ndsm_outline.shp", encoding="utf-8")
    except Exception as exc:
        print(f"  warning: could not overwrite ndsm_outline.shp in {out_dir}. ({exc})")
    try:
        result.to_crs("EPSG:4326").to_file(out_dir / "ndsm_outline.geojson", driver="GeoJSON", encoding="utf-8")
    except Exception as exc:
        print(f"  warning: could not overwrite ndsm_outline.geojson in {out_dir}. ({exc})")
    return result


def write_analysis_result(out_dir: Path, result: dict) -> None:
    (out_dir / "analysis_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def clear_analysis_fields(yajeok_data: dict) -> None:
    for feature in yajeok_data.get("features", []):
        props = feature.get("properties", {})
        for key in ANALYSIS_KEYS:
            props.pop(key, None)


def update_yajeok_geojson(yajeok_data: dict, matched_results: dict[int, dict]) -> None:
    clear_analysis_fields(yajeok_data)
    for feature in yajeok_data.get("features", []):
        props = feature.get("properties", {})
        yajeok_id = props.get("id")
        result = matched_results.get(yajeok_id)
        if not result:
            continue
        props.update({
            "분석가능": True,
            "분석상태": "분석 완료",
            "최고높이_m": result["최고높이_m"],
            "평균높이_m": result["평균높이_m"],
            "면적_m2": result["면적_m2"],
            "부피_m3": result["부피_m3"],
            "분석범위": result["분석범위"],
            "threshold_m": THRESHOLD_M,
            "outline_geojson": "/geojson/yajeok_ndsm_outlines.geojson",
        })
    YAJEOK_GEOJSON.write_text(json.dumps(yajeok_data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    yajeok_data, yajeok_points = load_yajeok_points()
    matched_results = {}
    outline_layers = []

    print("Analyzing Manure folders...")
    for manure_dir in sorted(DSM_DTM_DIR.glob("Manure#*"), key=lambda p: int(p.name.split("#")[-1]) if p.name.split("#")[-1].isdigit() else 9999):
        l1_dir = manure_dir / "L1"
        dsm_path, dtm_path, input_type = find_pair(l1_dir)
        if not dsm_path or not dtm_path:
            print(f"- {manure_dir.name}: skipped, DSM/DTM pair not found")
            continue

        out_dir = l1_dir / "output"
        ndsm_path, stats, b4326 = calculate_ndsm(dsm_path, dtm_path, out_dir)
        yajeok_id = match_yajeok_id(b4326, yajeok_points)
        outline = polygonize_ndsm(ndsm_path, out_dir, yajeok_id)

        result = {
            "manure": manure_dir.name,
            "dsm": str(dsm_path.relative_to(ROOT)),
            "dtm": str(dtm_path.relative_to(ROOT)),
            "ndsm": str(ndsm_path.relative_to(ROOT)),
            "input_type": input_type,
            "bounds4326": [round(v, 8) for v in b4326],
            "matched_yajeok_id": yajeok_id,
            "분석범위": str(l1_dir.relative_to(ROOT)).replace("\\", "/"),
            **stats,
        }
        write_analysis_result(out_dir, result)

        if yajeok_id is not None and stats["픽셀수"] > 0:
            if yajeok_id in matched_results:
                print(f"  warning: yajeok id {yajeok_id} already matched; keeping first result")
            else:
                matched_results[yajeok_id] = result
            if not outline.empty:
                outline_layers.append(outline.to_crs("EPSG:4326"))

        print(
            f"- {manure_dir.name}: input={input_type}, matched={yajeok_id}, "
            f"area={stats['면적_m2']} m2, volume={stats['부피_m3']} m3"
        )

    update_yajeok_geojson(yajeok_data, matched_results)

    if outline_layers:
        outlines = gpd.GeoDataFrame(
            pd.concat(outline_layers, ignore_index=True),
            geometry="geometry",
            crs="EPSG:4326",
        )
        FRONTEND_OUTLINES.parent.mkdir(parents=True, exist_ok=True)
        try:
            outlines.to_file(FRONTEND_OUTLINES, driver="GeoJSON", encoding="utf-8")
            print(f"Saved frontend outlines: {FRONTEND_OUTLINES}")
        except Exception as exc:
            print(f"  warning: could not overwrite frontend outlines. ({exc})")
    else:
        try:
            FRONTEND_OUTLINES.write_text(
                json.dumps({"type": "FeatureCollection", "features": []}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print("No matched outlines were saved.")
        except Exception as exc:
            print(f"  warning: could not overwrite empty frontend outlines. ({exc})")

    print("Done.")


if __name__ == "__main__":
    main()
