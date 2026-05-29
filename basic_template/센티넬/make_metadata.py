# -*- coding: utf-8 -*-
"""
sentinel_data/metadata.json 생성 스크립트
전처리된 파일 목록과 bbox 좌표를 저장
"""

import sys, os, io, json, warnings
from pathlib import Path

if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except Exception:
        pass

os.environ['PYTHONIOENCODING'] = 'utf-8'
warnings.filterwarnings('ignore')

SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = Path(os.environ.get('PROJECT_ROOT', str(SCRIPT_DIR.parent)))

# SENTINEL_DATA 환경변수 우선, 없으면 PROJECT_ROOT/sentinel_data
SENTINEL_DATA = Path(os.environ.get('SENTINEL_DATA', str(PROJECT_ROOT / 'sentinel_data')))

PROCESSED_DIR = SENTINEL_DATA / 'processed'
PREVIEW_DIR   = SENTINEL_DATA / 'preview'
METADATA_PATH = SENTINEL_DATA / 'metadata.json'


def get_tif_bbox(tif_path):
    """GeoTIFF에서 WGS84 bbox 추출"""
    try:
        import rasterio
        from rasterio.warp import transform_bounds
        with rasterio.open(tif_path) as src:
            bounds = transform_bounds(src.crs, 'EPSG:4326',
                                      src.bounds.left, src.bounds.bottom,
                                      src.bounds.right, src.bounds.top)
            return {
                'west':  round(bounds[0], 6),
                'south': round(bounds[1], 6),
                'east':  round(bounds[2], 6),
                'north': round(bounds[3], 6),
            }
    except Exception as e:
        print(f'  bbox 추출 실패: {e}', file=sys.stderr)
        return None


def generate_metadata():
    print(f'[make_metadata] SENTINEL_DATA: {SENTINEL_DATA}')
    print(f'[make_metadata] PROCESSED_DIR: {PROCESSED_DIR}')
    print(f'[make_metadata] PREVIEW_DIR: {PREVIEW_DIR}')

    tif_files = sorted(PROCESSED_DIR.glob('*_clipped.tif'))
    png_files = {f.stem.replace('_preview', ''): f for f in PREVIEW_DIR.glob('*_preview.png')}

    print(f'[make_metadata] tif 파일 수: {len(tif_files)}')
    print(f'[make_metadata] png 파일 수: {len(png_files)}')

    entries = []
    for tif in tif_files:
        date_str = tif.stem.replace('_clipped', '')
        png      = png_files.get(date_str)
        bbox     = get_tif_bbox(tif)

        entry = {
            'date':  date_str,
            'year':  int(date_str[:4]),
            'month': int(date_str[4:6]),
            'day':   int(date_str[6:8]),
            'label': f"{date_str[:4]}.{date_str[4:6]}.{date_str[6:8]}",
            'tif':   f'sentinel_data/processed/{tif.name}',
            'png':   f'sentinel_data/preview/{png.name}' if png else None,
            'bbox':  bbox,
        }
        entries.append(entry)
        print(f'  {date_str}: bbox={bbox}')

    metadata = {
        'total':   len(entries),
        'dates':   [e['date'] for e in entries],
        'entries': entries,
    }

    with open(METADATA_PATH, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    print(f'\n✅ metadata.json 저장 완료: {METADATA_PATH}')
    print(f'   총 {len(entries)}개 항목')
    return metadata


if __name__ == '__main__':
    generate_metadata()
