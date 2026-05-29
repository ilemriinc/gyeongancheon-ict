# -*- coding: utf-8 -*-
"""
경안천 Sentinel-2 다운로드 파이프라인
"""

import sys
import os
import io
import re
import json
import argparse
import requests
import zipfile
import warnings
import traceback
from pathlib import Path
from datetime import datetime

# ── 인코딩 설정 ────────────────────────────────────────────
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except Exception:
        pass

os.environ['PYTHONIOENCODING'] = 'utf-8'
warnings.filterwarnings('ignore')

# ── CDSE 계정 ──────────────────────────────────────────────
CDSE_USER     = 'lkj8151@gmail.com'
CDSE_PASSWORD = 'Hz#+!sjcw%gbW3~'

# ── 경로 설정 ──────────────────────────────────────────────
SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
SHP_PATH     = PROJECT_ROOT / '경안천_DB' / 'DB' / 'Layer' / 'MBSN.shp'

# 경안천 유역 기본 Bounding Box (SHP 로드 실패 시 사용)
DEFAULT_BBOX = (127.1, 37.2, 127.6, 37.7)


# ══════════════════════════════════════════════════════════
# 유틸리티
# ══════════════════════════════════════════════════════════

def log_json(msg, log_type='info', **kwargs):
    data = {'log': msg, 'logType': log_type, **kwargs}
    print(json.dumps(data, ensure_ascii=False), flush=True)


def get_bbox_wkt():
    """MBSN.shp → 단순 Bounding Box WKT"""
    if SHP_PATH.exists():
        try:
            import geopandas as gpd
            gdf = gpd.read_file(str(SHP_PATH))
            if gdf.crs is None or gdf.crs.to_epsg() != 4326:
                gdf = gdf.to_crs('EPSG:4326')
            try:
                union = gdf.geometry.union_all()
            except AttributeError:
                union = gdf.geometry.unary_union
            minx, miny, maxx, maxy = union.bounds
            log_json(f'경안천 bbox: {minx:.4f},{miny:.4f} ~ {maxx:.4f},{maxy:.4f}')
        except Exception as e:
            log_json(f'SHP 로드 실패: {e} — 기본 bbox 사용', 'warn')
            minx, miny, maxx, maxy = DEFAULT_BBOX
    else:
        log_json('SHP 없음 — 기본 bbox 사용', 'warn')
        minx, miny, maxx, maxy = DEFAULT_BBOX

    wkt = (f'POLYGON(({minx} {miny},{maxx} {miny},'
           f'{maxx} {maxy},{minx} {maxy},{minx} {miny}))')
    return wkt


def get_existing_dates(save_dir):
    existing = set()
    save_path = Path(save_dir)
    if not save_path.exists():
        return existing
    pattern = re.compile(r'S2[ABC]_MSIL2A_(\d{8})T')
    for item in save_path.iterdir():
        match = pattern.search(item.name)
        if match:
            try:
                existing.add(datetime.strptime(match.group(1), '%Y%m%d').date())
            except ValueError:
                pass
    return existing


def extract_date(product_name):
    match = re.search(r'S2[ABC]_MSIL2A_(\d{8})T', product_name)
    if match:
        return datetime.strptime(match.group(1), '%Y%m%d').date()
    return None


# ══════════════════════════════════════════════════════════
# CDSE 클라이언트
# ══════════════════════════════════════════════════════════

class CDSEClient:
    TOKEN_URL = 'https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token'
    ODATA_URL = 'https://catalogue.dataspace.copernicus.eu/odata/v1'

    def __init__(self):
        self.token = None

    def authenticate(self):
        data = {
            'client_id':  'cdse-public',
            'username':   CDSE_USER,
            'password':   CDSE_PASSWORD,
            'grant_type': 'password',
        }
        try:
            r = requests.post(self.TOKEN_URL, data=data, timeout=30)
            r.raise_for_status()
            self.token = r.json()['access_token']
            log_json('CDSE 인증 성공', 'success')
        except Exception as e:
            log_json(f'CDSE 인증 실패: {e}', 'error')
            raise

    def search_year(self, wkt, year, cloud_max, retries=2):
        filter_parts = [
            "Collection/Name eq 'SENTINEL-2'",
            "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' "
            "and att/OData.CSC.StringAttribute/Value eq 'S2MSI2A')",
            f"Attributes/OData.CSC.DoubleAttribute/any(att:att/Name eq 'cloudCover' "
            f"and att/OData.CSC.DoubleAttribute/Value le {cloud_max})",
            f"ContentDate/Start gt {year}-01-01T00:00:00.000Z",
            f"ContentDate/Start lt {year}-12-31T23:59:59.999Z",
            f"OData.CSC.Intersects(area=geography'SRID=4326;{wkt}')",
        ]
        params = {
            '$filter':  ' and '.join(filter_parts),
            '$orderby': 'ContentDate/Start desc',
            '$top':     1000,
            '$expand':  'Attributes',
        }

        for attempt in range(retries + 1):
            try:
                r = requests.get(f'{self.ODATA_URL}/Products', params=params, timeout=90)
                r.raise_for_status()
                data = r.json()
                products = data.get('value', [])

                while '@odata.nextLink' in data:
                    r = requests.get(data['@odata.nextLink'], timeout=90)
                    r.raise_for_status()
                    data = r.json()
                    products.extend(data.get('value', []))

                return products

            except requests.exceptions.Timeout:
                if attempt < retries:
                    log_json(f'  타임아웃 — {attempt+1}/{retries} 재시도 중...', 'warn')
                else:
                    log_json(f'  {year}년 검색 타임아웃', 'warn')
                    return []
            except Exception as e:
                log_json(f'  {year}년 검색 오류: {str(e)[:100]}', 'error')
                return []


# ══════════════════════════════════════════════════════════
# 검색 액션
# ══════════════════════════════════════════════════════════

def action_search(args):
    months = [int(m) for m in args.months.split(',')] if args.months else None
    log_json(f'검색 파라미터: {args.start_year}~{args.end_year}년, 월={months}, 구름={args.cloud_max}%')

    wkt    = get_bbox_wkt()
    client = CDSEClient()
    client.authenticate()

    all_products = []
    for year in range(args.start_year, args.end_year + 1):
        log_json(f'{year}년 검색 중...')
        products = client.search_year(wkt, year, args.cloud_max)
        log_json(f'  {year}년: {len(products)}개 발견')
        all_products.extend(products)

    log_json(f'전체 검색 결과: {len(all_products)}개')

    filtered = []
    for p in all_products:
        d = extract_date(p.get('Name', ''))
        if not d:
            continue
        if months and d.month not in months:
            continue
        filtered.append(p)

    log_json(f'월 필터 후: {len(filtered)}개')

    existing_dates = get_existing_dates(args.save_dir)
    filtered_dates = {extract_date(p.get('Name','')) for p in filtered if extract_date(p.get('Name',''))}
    existing_count = len(existing_dates & filtered_dates)
    new_count      = len([p for p in filtered if extract_date(p.get('Name','')) not in existing_dates])

    result = {
        'total':    len(filtered),
        'existing': existing_count,
        'newCount': new_count,
    }
    print(json.dumps(result, ensure_ascii=False), flush=True)


# ══════════════════════════════════════════════════════════
# 다운로드 액션
# ══════════════════════════════════════════════════════════

def action_download(args):
    months   = [int(m) for m in args.months.split(',')] if args.months else None
    wkt      = get_bbox_wkt()
    save_dir = args.save_dir
    Path(save_dir).mkdir(parents=True, exist_ok=True)

    client = CDSEClient()
    client.authenticate()

    all_products = []
    for year in range(args.start_year, args.end_year + 1):
        log_json(f'{year}년 검색 중...')
        products = client.search_year(wkt, year, args.cloud_max)
        all_products.extend(products)

    existing_dates = get_existing_dates(save_dir)
    to_download = []
    for p in all_products:
        d = extract_date(p.get('Name', ''))
        if not d: continue
        if months and d.month not in months: continue
        if d in existing_dates: continue
        to_download.append(p)

    total   = len(to_download)
    success = 0
    fail    = 0

    log_json(f'다운로드 대상: {total}개', 'info', progress=0)

    for i, product in enumerate(to_download, 1):
        name     = product.get('Name', '').replace('.SAFE', '')
        zip_path = Path(save_dir) / f'{name}.zip'

        log_json(f'({i}/{total}) {name[:45]}...',
                 progress=int((i-1)/total*100), success=success, fail=fail)

        try:
            url       = f'https://zipper.dataspace.copernicus.eu/odata/v1/Products({product["Id"]})/$value'
            safe_path = Path(save_dir) / f'{name}.SAFE'

            if safe_path.exists():
                success += 1
            else:
                session = requests.Session()
                session.headers.update({'Authorization': f'Bearer {client.token}'})
                r = session.get(url, stream=True, allow_redirects=True, timeout=120)
                if r.status_code == 401:
                    client.authenticate()
                    session.headers.update({'Authorization': f'Bearer {client.token}'})
                    r = session.get(url, stream=True, allow_redirects=True, timeout=120)
                r.raise_for_status()

                with open(zip_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk: f.write(chunk)

                with zipfile.ZipFile(zip_path, 'r') as zf:
                    zf.extractall(save_dir)
                zip_path.unlink()
                success += 1

        except Exception as e:
            try:
                if zip_path.exists(): zip_path.unlink()
            except Exception:
                pass
            log_json(f'실패: {str(e)[:80]}', 'error')
            fail += 1

        log_json(f'진행: {i}/{total}',
                 progress=int(i/total*100), success=success, fail=fail)

    log_json(f'완료! 성공: {success}, 실패: {fail}', 'success',
             status='done', progress=100, success=success, fail=fail, savePath=save_dir)


# ══════════════════════════════════════════════════════════
# 진입점
# ══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--action',     required=True, choices=['search', 'download'])
    parser.add_argument('--start-year', required=True, type=int)
    parser.add_argument('--end-year',   required=True, type=int)
    parser.add_argument('--cloud-max',  required=True, type=int)
    parser.add_argument('--save-dir',   required=True)
    parser.add_argument('--months',     default=None)
    args = parser.parse_args()

    try:
        if args.action == 'search':
            action_search(args)
        elif args.action == 'download':
            action_download(args)
    except KeyboardInterrupt:
        log_json('중단됨', 'warn', status='stopped')
        sys.exit(0)
    except Exception as e:
        log_json(f'오류: {str(e)}', 'error', status='error')
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
