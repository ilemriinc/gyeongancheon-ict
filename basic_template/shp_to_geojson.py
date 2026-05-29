import geopandas as gpd
import os

# 입력 폴더 / 출력 폴더
INPUT_DIR = r"C:\Users\user\Desktop\경안천_ICT\basic_template\경안천_DB\DB\Layer"
OUTPUT_DIR = r"C:\Users\user\Desktop\경안천_ICT\basic_template\경안천_DB\DB\GeoJSON"

# 출력 폴더 없으면 자동 생성
os.makedirs(OUTPUT_DIR, exist_ok=True)

# SHP 파일 목록 찾기
shp_files = [f for f in os.listdir(INPUT_DIR) if f.endswith(".shp")]
print(f"총 {len(shp_files)}개 SHP 파일 발견\n")

for shp_file in shp_files:
    shp_path = os.path.join(INPUT_DIR, shp_file)
    output_name = os.path.splitext(shp_file)[0] + ".geojson"
    output_path = os.path.join(OUTPUT_DIR, output_name)

    try:
        print(f"변환 중: {shp_file}")
        gdf = gpd.read_file(shp_path)
        print(f"  → {len(gdf)}개 피처, CRS: {gdf.crs}")

        # WGS84(EPSG:4326)로 좌표계 변환
        if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
            gdf = gdf.to_crs(epsg=4326)
            print(f"  → 좌표계 변환 완료 (EPSG:4326)")

        gdf.to_file(output_path, driver="GeoJSON", encoding="utf-8")
        print(f"  ✅ 완료: {output_name}\n")

    except Exception as e:
        print(f"  ❌ 오류 ({shp_file}): {e}\n")

print("🎉 전체 변환 완료!")
print(f"📁 저장 위치: {OUTPUT_DIR}")
