# -*- coding: utf-8 -*-
"""
경안천 Sentinel-2 전처리 파이프라인
- GeoTIFF 저장: sentinel_data/processed/
- PNG 미리보기(투명): sentinel_data/preview/
- 전처리 성공 시 .SAFE 폴더 자동 삭제
"""

import sys, os, io, json, argparse, warnings, traceback, shutil
import numpy as np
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
PROJECT_ROOT = SCRIPT_DIR.parent
SHP_PATH     = PROJECT_ROOT / '경안천_DB' / 'DB' / 'Layer' / 'MBSN.shp'


def log_json(msg, log_type='info', **kwargs):
    data = {'log': msg, 'logType': log_type, **kwargs}
    print(json.dumps(data, ensure_ascii=False), flush=True)


def get_date_str(safe_folder):
    import re
    match = re.search(r'_(\d{8})T', safe_folder.name)
    return match.group(1) if match else safe_folder.name[:8]


def find_band_files(safe_folder):
    granule_list = list((safe_folder / 'GRANULE').glob('L2A_*'))
    if not granule_list:
        raise FileNotFoundError(f'GRANULE/L2A_* 없음: {safe_folder}')
    img_dir = granule_list[0] / 'IMG_DATA'
    bands = {}
    for band, res in [('B02','R10m'), ('B03','R10m'), ('B04','R10m'), ('B08','R10m'), ('B05','R20m')]:
        res_num = res[1:-1]
        matches = list((img_dir / res).glob(f'*_{band}_{res_num}m.jp2'))
        if not matches:
            raise FileNotFoundError(f'{band} 없음: {img_dir / res}')
        bands[band] = matches[0]
    return bands


def save_preview_png(bands_data, clip_profile, date_str, preview_dir):
    """RGBA PNG 저장 — 검정(nodata) 영역은 투명 처리"""
    from PIL import Image

    preview_path = preview_dir / f'{date_str}_preview.png'
    if preview_path.exists():
        return str(preview_path)

    try:
        h = clip_profile['height']
        w = clip_profile['width']

        r = bands_data['B04'].astype(np.float32)[:h, :w]
        g = bands_data['B03'].astype(np.float32)[:h, :w]
        b = bands_data['B02'].astype(np.float32)[:h, :w]

        def stretch(arr):
            valid = arr[arr > 0]
            if len(valid) == 0: return np.zeros_like(arr)
            p2, p98 = np.percentile(valid, 2), np.percentile(valid, 98)
            if p98 == p2: p98 = p2 + 1
            return np.clip((arr - p2) / (p98 - p2), 0, 1)

        rgb_uint8 = (np.stack([stretch(r), stretch(g), stretch(b)], axis=-1) * 255).astype(np.uint8)

        # 검정(nodata) 픽셀 → 투명 (R+G+B < 15)
        alpha = np.where(
            rgb_uint8[:,:,0].astype(int) + rgb_uint8[:,:,1].astype(int) + rgb_uint8[:,:,2].astype(int) < 15,
            0, 255
        ).astype(np.uint8)

        rgba = np.dstack([rgb_uint8, alpha])
        img  = Image.fromarray(rgba, mode='RGBA')

        # 최대 1000px 축소
        max_size = 1000
        if img.width > max_size or img.height > max_size:
            ratio = min(max_size / img.width, max_size / img.height)
            img = img.resize((int(img.width*ratio), int(img.height*ratio)), Image.LANCZOS)

        img.save(str(preview_path), 'PNG', optimize=True)
        return str(preview_path)

    except Exception as e:
        log_json(f'  PNG 저장 실패: {e}', 'warn')
        return None


def process_single(safe_folder, output_dir, preview_dir, gdf):
    import rasterio, rasterio.io as rio_io
    from rasterio.mask import mask as rio_mask
    from rasterio.enums import Resampling
    from rasterio.warp import reproject

    date_str     = get_date_str(safe_folder)
    output_path  = output_dir  / f'{date_str}_clipped.tif'
    preview_path = preview_dir / f'{date_str}_preview.png'

    if output_path.exists() and preview_path.exists():
        log_json(f'  스킵 (이미 존재): {date_str}', 'info')
        return str(output_path)

    try:
        band_files = find_band_files(safe_folder)

        with rasterio.open(band_files['B02']) as src:
            crs = src.crs; dst_transform = src.transform
            dst_height = src.height; dst_width = src.width

        shapes = None
        if gdf is not None:
            try: shapes = list(gdf.to_crs(crs).geometry)
            except Exception as e: log_json(f'  SHP 변환 실패: {e}', 'warn')

        bands_data = {}; clip_profile = None

        for band_name, band_path in band_files.items():
            with rasterio.open(band_path) as src:
                if band_name == 'B05':
                    b05_10m = np.empty((dst_height, dst_width), dtype=np.float32)
                    reproject(source=rasterio.band(src,1), destination=b05_10m,
                              src_transform=src.transform, src_crs=src.crs,
                              dst_transform=dst_transform, dst_crs=crs,
                              resampling=Resampling.bilinear)
                    if shapes:
                        tmp_p = {'driver':'GTiff','dtype':'float32','width':dst_width,
                                 'height':dst_height,'count':1,'crs':crs,'transform':dst_transform}
                        with rio_io.MemoryFile() as mf:
                            with mf.open(**tmp_p) as tmp: tmp.write(b05_10m[np.newaxis,:,:])
                            with mf.open() as tmp: clipped, _ = rio_mask(tmp, shapes, crop=True, filled=True, nodata=0)
                        bands_data['B05'] = clipped[0]
                    else:
                        bands_data['B05'] = b05_10m
                else:
                    if shapes: clipped, transform = rio_mask(src, shapes, crop=True, filled=True, nodata=0)
                    else: clipped = src.read(); transform = src.transform
                    bands_data[band_name] = clipped[0]
                    if clip_profile is None:
                        clip_profile = {'driver':'GTiff','dtype':'float32','nodata':0,
                                        'width':clipped.shape[2],'height':clipped.shape[1],
                                        'count':5,'crs':crs,'transform':transform,'compress':'lzw'}

        if clip_profile is None: raise RuntimeError('clip_profile 생성 실패')

        # GeoTIFF 저장
        if not output_path.exists():
            band_order = ['B02','B03','B04','B05','B08']
            ch, cw = clip_profile['height'], clip_profile['width']
            stack = np.stack([np.clip(bands_data[b].astype(np.float32)[:ch,:cw]/10000.0,0,1) for b in band_order])
            with rasterio.open(output_path, 'w', **clip_profile) as dst: dst.write(stack)
            log_json(f'  📦 GeoTIFF: {output_path.name}')

        # PNG 미리보기 저장
        if not preview_path.exists():
            png = save_preview_png(bands_data, clip_profile, date_str, preview_dir)
            if png: log_json(f'  🖼 PNG: {Path(png).name}', 'success')

        return str(output_path)

    except Exception as e:
        log_json(f'  ❌ [{date_str}] {str(e)}', 'error')
        print(f'[ERROR] {date_str}:\n{traceback.format_exc()}', file=sys.stderr, flush=True)
        return None


def action_preprocess(args):
    raw_dir     = Path(args.raw_dir)
    output_dir  = Path(args.output_dir)
    preview_dir = Path(args.preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    safe_folders = sorted(raw_dir.glob('*.SAFE'))
    total = len(safe_folders)

    if total == 0:
        log_json('처리할 SAFE 폴더가 없습니다.', 'warn', status='done', progress=100, success=0, fail=0)
        return

    log_json(f'전처리 시작: {total}개 SAFE 폴더')

    gdf = None
    try:
        import geopandas as gpd
        if SHP_PATH.exists():
            gdf = gpd.read_file(str(SHP_PATH))
            log_json(f'SHP 로드: {len(gdf)}개 피처')
        else:
            log_json('SHP 없음', 'warn')
    except Exception as e:
        log_json(f'SHP 실패: {e}', 'warn')

    success = 0; fail = 0

    for i, sf in enumerate(safe_folders, 1):
        date_str = get_date_str(sf)
        log_json(f'({i}/{total}) {date_str} 처리 중...', progress=int((i-1)/total*100), success=success, fail=fail)
        result = process_single(sf, output_dir, preview_dir, gdf)
        if result:
            success += 1
            # ── 전처리 성공 시 .SAFE 폴더 자동 삭제 ──
            try:
                shutil.rmtree(sf)
                log_json(f'  🗑 SAFE 삭제 완료: {sf.name}')
            except Exception as e:
                log_json(f'  ⚠ SAFE 삭제 실패: {e}', 'warn')
        else:
            fail += 1
        log_json(f'({i}/{total}) {date_str} {"완료" if result else "실패"}',
                 log_type='success' if result else 'error',
                 progress=int(i/total*100), success=success, fail=fail)

    log_json(f'전처리 완료! 성공: {success}개, 실패: {fail}개',
             'success' if fail==0 else 'warn',
             status='done', progress=100, success=success, fail=fail,
             outputDir=str(output_dir), previewDir=str(preview_dir))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--action',      required=True, choices=['preprocess'])
    parser.add_argument('--raw-dir',     required=True)
    parser.add_argument('--output-dir',  required=True)
    parser.add_argument('--preview-dir', required=True)
    args = parser.parse_args()
    try:
        if args.action == 'preprocess': action_preprocess(args)
    except KeyboardInterrupt:
        log_json('중단됨', 'warn', status='stopped'); sys.exit(0)
    except Exception as e:
        log_json(f'오류: {str(e)}', 'error', status='error')
        traceback.print_exc(); sys.exit(1)


if __name__ == '__main__':
    main()
