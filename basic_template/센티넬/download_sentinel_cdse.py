# -*- coding: utf-8 -*-
"""
Sentinel-2 영상 다운로드 스크립트 (CDSE API 사용)
Copernicus Data Space Ecosystem (CDSE) OAuth2 인증 및 OData API 사용

주남저수지 영역에 대한 Sentinel-2 Level-2A 영상을 다운로드합니다.
이미 다운로드된 날짜는 자동으로 제외됩니다.
"""

import os
import re
import requests
import geopandas as gpd
from datetime import datetime, date
from pathlib import Path
import zipfile
from tqdm import tqdm

# ================= 사용자 설정 =================
# CDSE 계정 정보 (https://dataspace.copernicus.eu 에서 가입)
CDSE_USER = 'lkj8151@gmail.com'
CDSE_PASSWORD = 'Hz#+!sjcw%gbW3~'

# 경로 설정
SHP_PATH = r'C:\project\ERO_WQ\녹조\주남저수지유역\주남저수지_호내.shp'
DOWNLOAD_PATH = r'C:\project\ERO_WQ\녹조\위성자료\센티넬'

# 검색 조건
MAX_CLOUD_COVER = 20              # 구름 피복률 최대값 (%)

# 다운로드할 연도와 월 선택 (None이면 전체 선택)
# 예시: YEARS = [2023, 2024] 또는 YEARS = None (전체)
# 예시: MONTHS = [4, 5, 6, 7, 8, 9, 10] 또는 MONTHS = None (전체)
YEARS = list(range(2010, 2026))   # 2010~2025년
MONTHS = [4, 5, 6, 7, 8, 9, 10]   # 4~10월

# 검색 기간 (연도/월 필터와 별개로 전체 검색 범위 설정)
START_DATE = '2010-01-01'         # 검색 시작일 (YYYY-MM-DD)
END_DATE = date.today().strftime('%Y-%m-%d')  # 검색 종료일

# 자동 압축 해제 여부
AUTO_UNZIP = True
DELETE_ZIP_AFTER_UNZIP = True
# =============================================


class CDSEDownloader:
    """CDSE(Copernicus Data Space Ecosystem) Sentinel-2 다운로더"""
    
    TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    ODATA_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1"
    
    def __init__(self, username, password):
        self.username = username
        self.password = password
        self.access_token = None
        
    def get_access_token(self):
        """OAuth2 액세스 토큰 발급"""
        data = {
            "client_id": "cdse-public",
            "username": self.username,
            "password": self.password,
            "grant_type": "password",
        }
        
        try:
            response = requests.post(self.TOKEN_URL, data=data)
            response.raise_for_status()
            self.access_token = response.json()["access_token"]
            print("✓ CDSE 인증 성공")
            return self.access_token
        except requests.exceptions.HTTPError as e:
            print(f"✗ 인증 실패: {e}")
            print("  - CDSE 계정 정보를 확인하세요.")
            print("  - https://dataspace.copernicus.eu 에서 가입 필요")
            raise
            
    def search_products(self, footprint_wkt, start_date, end_date, max_cloud_cover=20):
        """
        OData API를 사용하여 제품 검색
        
        Parameters:
        -----------
        footprint_wkt : str
            검색 영역 WKT (Well-Known Text) 형식
        start_date : str
            검색 시작일 (YYYY-MM-DD)
        end_date : str
            검색 종료일 (YYYY-MM-DD)
        max_cloud_cover : float
            최대 구름 피복률 (%)
            
        Returns:
        --------
        list : 검색된 제품 목록
        """
        all_products = []
        
        # 연도별로 나눠서 검색 (타임아웃 방지)
        start_year = int(start_date[:4])
        end_year = int(end_date[:4])
        
        for year in range(start_year, end_year + 1):
            year_start = f"{year}-01-01"
            year_end = f"{year}-12-31"
            
            # 시작/종료 날짜 조정
            if year == start_year:
                year_start = start_date
            if year == end_year:
                year_end = end_date
                
            print(f"  {year}년 검색 중...")
            
            products = self._search_single_period(footprint_wkt, year_start, year_end, max_cloud_cover)
            all_products.extend(products)
            print(f"    → {len(products)}개 발견")
            
        print(f"✓ 검색 완료: 총 {len(all_products)}개 영상 발견")
        return all_products
        
    def _search_single_period(self, footprint_wkt, start_date, end_date, max_cloud_cover):
        """단일 기간 검색 (내부 함수)"""
        # OData 필터 구성
        # Sentinel-2 Level-2A, 구름 조건, 날짜 조건, 공간 조건
        filter_parts = [
            "Collection/Name eq 'SENTINEL-2'",
            "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' and att/OData.CSC.StringAttribute/Value eq 'S2MSI2A')",
            f"Attributes/OData.CSC.DoubleAttribute/any(att:att/Name eq 'cloudCover' and att/OData.CSC.DoubleAttribute/Value le {max_cloud_cover})",
            f"ContentDate/Start gt {start_date}T00:00:00.000Z",
            f"ContentDate/Start lt {end_date}T23:59:59.999Z",
            f"OData.CSC.Intersects(area=geography'SRID=4326;{footprint_wkt}')"
        ]
        
        filter_query = " and ".join(filter_parts)
        
        # API 요청
        url = f"{self.ODATA_URL}/Products"
        params = {
            "$filter": filter_query,
            "$orderby": "ContentDate/Start desc",
            "$top": 1000,  # 최대 검색 수
            "$expand": "Attributes"
        }
        
        print("영상 검색 중...")
        
        all_products = []
        
        try:
            response = requests.get(url, params=params, timeout=60)
            response.raise_for_status()
            data = response.json()
            
            products = data.get("value", [])
            all_products.extend(products)
            
            # 페이징 처리 (다음 페이지가 있으면 계속 요청)
            while "@odata.nextLink" in data:
                response = requests.get(data["@odata.nextLink"], timeout=60)
                response.raise_for_status()
                data = response.json()
                all_products.extend(data.get("value", []))
                
            return all_products
            
        except requests.exceptions.Timeout:
            print(f"    ⚠ 타임아웃 발생, 건너뛰")
            return all_products
        except requests.exceptions.HTTPError as e:
            print(f"    ✗ 검색 실패: {e}")
            return all_products
            
    def download_product(self, product_id, product_name, output_dir, unzip=True, delete_zip=True):
        """
        제품 다운로드
        
        Parameters:
        -----------
        product_id : str
            제품 ID
        product_name : str
            제품 이름 (파일명으로 사용)
        output_dir : str
            저장 디렉토리
        unzip : bool
            다운로드 후 자동 압축 해제
        delete_zip : bool
            압축 해제 후 zip 파일 삭제
        """
        if not self.access_token:
            self.get_access_token()
            
        # CDSE Zipper 다운로드 URL (공식 방식)
        download_url = f"https://zipper.dataspace.copernicus.eu/odata/v1/Products({product_id})/$value"
        
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        # 출력 경로
        zip_path = Path(output_dir) / f"{product_name}.zip"
        safe_path = Path(output_dir) / f"{product_name}.SAFE"
        
        # 이미 SAFE 폴더가 있으면 스킵
        if safe_path.exists():
            print(f"  → 이미 존재: {product_name}")
            return True
            
        try:
            # 세션 사용 (redirect 처리)
            session = requests.Session()
            session.headers.update(headers)
            
            # 스트리밍 다운로드
            response = session.get(download_url, stream=True, allow_redirects=True, timeout=60)
            
            # 토큰 만료 시 재발급 후 재시도
            if response.status_code == 401:
                print("  토큰 갱신 중...")
                self.get_access_token()
                session.headers.update({"Authorization": f"Bearer {self.access_token}"})
                response = session.get(download_url, stream=True, allow_redirects=True, timeout=60)
                
            response.raise_for_status()
            
            # 파일 크기 확인
            total_size = int(response.headers.get('content-length', 0))
            
            # 진행률 표시하며 다운로드
            with open(zip_path, 'wb') as f:
                with tqdm(total=total_size, unit='B', unit_scale=True, 
                         desc=f"  {product_name[:30]}...", leave=False) as pbar:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            pbar.update(len(chunk))
                            
            print(f"  ✓ 다운로드 완료: {product_name}")
            
            # 압축 해제
            if unzip:
                print(f"    압축 해제 중...")
                try:
                    with zipfile.ZipFile(zip_path, 'r') as zf:
                        zf.extractall(output_dir)
                    print(f"    ✓ 압축 해제 완료")
                    
                    # zip 파일 삭제
                    if delete_zip:
                        zip_path.unlink()
                except zipfile.BadZipFile:
                    print(f"    ✗ 압축 해제 실패: 손상된 파일")
                    zip_path.unlink()
                    return False
                    
            return True
            
        except requests.exceptions.HTTPError as e:
            print(f"  ✗ 다운로드 실패: {e}")
            if hasattr(e, 'response') and e.response is not None:
                print(f"    상태 코드: {e.response.status_code}")
                try:
                    err_text = e.response.text[:300] if e.response.text else "No response body"
                    print(f"    응답: {err_text}")
                except:
                    pass
            # 실패한 파일 삭제
            if zip_path.exists():
                zip_path.unlink()
            return False
        except requests.exceptions.Timeout:
            print(f"  ✗ 다운로드 타임아웃")
            if zip_path.exists():
                zip_path.unlink()
            return False
        except Exception as e:
            print(f"  ✗ 예상치 못한 오류: {e}")
            if zip_path.exists():
                zip_path.unlink()
            return False


def get_existing_dates(download_path):
    """
    다운로드 폴더에서 이미 보유한 영상의 촬영 날짜 추출
    
    .SAFE 폴더와 .zip 파일 모두 확인
    파일명 예시: S2A_MSIL2A_20231025T020651_... -> 2023-10-25
    """
    existing_dates = set()
    
    download_dir = Path(download_path)
    if not download_dir.exists():
        download_dir.mkdir(parents=True, exist_ok=True)
        return existing_dates
        
    # 날짜 추출 패턴 (YYYYMMDD)
    date_pattern = re.compile(r'S2[ABC]_MSIL2A_(\d{8})T')
    
    for item in download_dir.iterdir():
        # .SAFE 폴더 또는 .zip 파일
        if item.suffix in ['.SAFE', '.zip'] or item.is_dir():
            match = date_pattern.search(item.name)
            if match:
                date_str = match.group(1)
                try:
                    date_obj = datetime.strptime(date_str, '%Y%m%d').date()
                    existing_dates.add(date_obj)
                except ValueError:
                    continue
                    
    return existing_dates


def extract_sensing_date(product_name):
    """제품 이름에서 촬영 날짜 추출"""
    date_pattern = re.compile(r'S2[ABC]_MSIL2A_(\d{8})T')
    match = date_pattern.search(product_name)
    if match:
        return datetime.strptime(match.group(1), '%Y%m%d').date()
    return None


def filter_by_year_month(sensing_date, years=None, months=None):
    """
    연도와 월 필터 적용
    
    Parameters:
    -----------
    sensing_date : date
        촬영 날짜
    years : list or None
        허용할 연도 리스트 (None이면 전체 허용)
    months : list or None
        허용할 월 리스트 (None이면 전체 허용)
        
    Returns:
    --------
    bool : 필터 통과 여부
    """
    if years is not None and sensing_date.year not in years:
        return False
    if months is not None and sensing_date.month not in months:
        return False
    return True


def main():
    print("=" * 60)
    print("Sentinel-2 영상 다운로드 (CDSE)")
    print("=" * 60)
    
    # 1. Shapefile 로드 및 WKT 변환
    print("\n[1] ROI(관심영역) 설정")
    try:
        gdf = gpd.read_file(SHP_PATH)
        
        # WGS84 좌표계로 변환
        if gdf.crs is None or gdf.crs.to_epsg() != 4326:
            gdf = gdf.to_crs('EPSG:4326')
            
        # 모든 지오메트리를 하나로 합침
        footprint = gdf.geometry.unary_union
        footprint_wkt = footprint.wkt
        
        print(f"  Shapefile: {Path(SHP_PATH).name}")
        print(f"  좌표계: EPSG:4326 (WGS84)")
        print(f"  영역 범위: {footprint.bounds}")
        
    except Exception as e:
        print(f"✗ Shapefile 로드 실패: {e}")
        return
        
    # 2. 기존 보유 날짜 확인
    print("\n[2] 기존 데이터 확인")
    existing_dates = get_existing_dates(DOWNLOAD_PATH)
    print(f"  보유 중인 날짜: {len(existing_dates)}일")
    if existing_dates:
        sorted_dates = sorted(existing_dates)
        print(f"  기간: {sorted_dates[0]} ~ {sorted_dates[-1]}")
    
    # 3. CDSE 인증 및 검색
    print("\n[3] CDSE 연결 및 영상 검색")
    downloader = CDSEDownloader(CDSE_USER, CDSE_PASSWORD)
    
    try:
        downloader.get_access_token()
    except Exception:
        return
        
    try:
        products = downloader.search_products(
            footprint_wkt=footprint_wkt,
            start_date=START_DATE,
            end_date=END_DATE,
            max_cloud_cover=MAX_CLOUD_COVER
        )
    except Exception as e:
        print(f"✗ 검색 중 오류 발생: {e}")
        return
        
    if not products:
        print("  조건에 맞는 영상이 없습니다.")
        return
        
    # 4. 연도/월 필터 및 중복 날짜 필터링
    print("\n[4] 연도/월 필터 및 중복 날짜 필터링")
    
    # 필터 조건 출력
    if YEARS:
        print(f"  선택된 연도: {YEARS}")
    else:
        print("  선택된 연도: 전체")
    if MONTHS:
        print(f"  선택된 월: {MONTHS}")
    else:
        print("  선택된 월: 전체")
    
    new_products = []
    filtered_by_date = 0  # 연도/월 필터로 제외된 수
    
    for product in products:
        product_name = product.get("Name", "")
        sensing_date = extract_sensing_date(product_name)
        
        if not sensing_date:
            continue
            
        # 연도/월 필터 적용
        if not filter_by_year_month(sensing_date, YEARS, MONTHS):
            filtered_by_date += 1
            continue
            
        # 이미 보유한 날짜 제외
        if sensing_date in existing_dates:
            continue
            
        new_products.append({
            "id": product["Id"],
            "name": product_name.replace(".SAFE", ""),  # .SAFE 제거
            "date": sensing_date,
            "cloud_cover": None  # 속성에서 추출 가능
        })
        
        # 구름 피복률 추출
        for attr in product.get("Attributes", []):
            if attr.get("Name") == "cloudCover":
                new_products[-1]["cloud_cover"] = attr.get("Value")
                break
                    
    # 날짜순 정렬 (최신순)
    new_products.sort(key=lambda x: x["date"], reverse=True)
    
    already_owned = len(products) - len(new_products) - filtered_by_date
    
    print(f"\n  전체 검색 영상: {len(products)}개")
    if filtered_by_date > 0:
        print(f"  연도/월 필터로 제외: {filtered_by_date}개")
    print(f"  이미 보유한 영상: {already_owned}개")
    print(f"  새로 다운로드할 영상: {len(new_products)}개")
    
    if not new_products:
        print("\n새로운 영상이 없습니다. 종료합니다.")
        return
        
    # 다운로드할 영상 목록 출력
    print("\n  다운로드 대상:")
    for i, p in enumerate(new_products[:10], 1):  # 처음 10개만 표시
        cloud = f"{p['cloud_cover']:.1f}%" if p['cloud_cover'] is not None else "N/A"
        print(f"    {i}. {p['date']} (구름: {cloud})")
    if len(new_products) > 10:
        print(f"    ... 외 {len(new_products) - 10}개")
        
    # 5. 다운로드 실행
    print("\n[5] 다운로드 시작")
    print(f"  저장 경로: {DOWNLOAD_PATH}")
    print("-" * 60)
    
    success_count = 0
    fail_count = 0
    
    for i, product in enumerate(new_products, 1):
        print(f"\n({i}/{len(new_products)}) {product['name']}")
        
        success = downloader.download_product(
            product_id=product["id"],
            product_name=product["name"],
            output_dir=DOWNLOAD_PATH,
            unzip=AUTO_UNZIP,
            delete_zip=DELETE_ZIP_AFTER_UNZIP
        )
        
        if success:
            success_count += 1
        else:
            fail_count += 1
            
    # 6. 결과 요약
    print("\n" + "=" * 60)
    print("다운로드 완료")
    print("=" * 60)
    print(f"  성공: {success_count}개")
    print(f"  실패: {fail_count}개")
    print(f"  저장 위치: {DOWNLOAD_PATH}")


if __name__ == "__main__":
    main()
