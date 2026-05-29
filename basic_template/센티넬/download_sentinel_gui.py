# -*- coding: utf-8 -*-
"""
Sentinel-2 영상 다운로드 GUI
Copernicus Data Space Ecosystem (CDSE) API 사용

기능:
- 연도/월/구름량 선택
- Shapefile 업로드 또는 경위도 좌표 입력
- 저장 폴더 선택
- 다운로드 진행 상황 표시
"""

import os
import re
import sys
import requests
import threading
from datetime import datetime, date
from pathlib import Path
import zipfile

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# geopandas는 선택적 (shapefile 사용 시 필요)
try:
    import geopandas as gpd
    HAS_GEOPANDAS = True
except ImportError:
    HAS_GEOPANDAS = False


class CDSEDownloader:
    """CDSE Sentinel-2 다운로더"""
    
    TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    ODATA_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1"
    
    def __init__(self, username, password):
        self.username = username
        self.password = password
        self.access_token = None
        self.stop_flag = False
        
    def get_access_token(self):
        """OAuth2 액세스 토큰 발급"""
        data = {
            "client_id": "cdse-public",
            "username": self.username,
            "password": self.password,
            "grant_type": "password",
        }
        
        response = requests.post(self.TOKEN_URL, data=data, timeout=30)
        response.raise_for_status()
        self.access_token = response.json()["access_token"]
        return self.access_token
        
    def search_products(self, footprint_wkt, start_date, end_date, max_cloud_cover, callback=None):
        """연도별로 나눠서 제품 검색"""
        all_products = []
        
        start_year = int(start_date[:4])
        end_year = int(end_date[:4])
        
        for year in range(start_year, end_year + 1):
            if self.stop_flag:
                break
                
            year_start = f"{year}-01-01"
            year_end = f"{year}-12-31"
            
            if year == start_year:
                year_start = start_date
            if year == end_year:
                year_end = end_date
                
            if callback:
                callback(f"{year}년 검색 중...")
            
            products = self._search_single_period(footprint_wkt, year_start, year_end, max_cloud_cover)
            all_products.extend(products)
            
            if callback:
                callback(f"  → {len(products)}개 발견")
            
        return all_products
        
    def _search_single_period(self, footprint_wkt, start_date, end_date, max_cloud_cover):
        """단일 기간 검색"""
        filter_parts = [
            "Collection/Name eq 'SENTINEL-2'",
            "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' and att/OData.CSC.StringAttribute/Value eq 'S2MSI2A')",
            f"Attributes/OData.CSC.DoubleAttribute/any(att:att/Name eq 'cloudCover' and att/OData.CSC.DoubleAttribute/Value le {max_cloud_cover})",
            f"ContentDate/Start gt {start_date}T00:00:00.000Z",
            f"ContentDate/Start lt {end_date}T23:59:59.999Z",
            f"OData.CSC.Intersects(area=geography'SRID=4326;{footprint_wkt}')"
        ]
        
        filter_query = " and ".join(filter_parts)
        
        url = f"{self.ODATA_URL}/Products"
        params = {
            "$filter": filter_query,
            "$orderby": "ContentDate/Start desc",
            "$top": 1000,
            "$expand": "Attributes"
        }
        
        all_products = []
        
        try:
            response = requests.get(url, params=params, timeout=60)
            response.raise_for_status()
            data = response.json()
            
            products = data.get("value", [])
            all_products.extend(products)
            
            while "@odata.nextLink" in data:
                if self.stop_flag:
                    break
                response = requests.get(data["@odata.nextLink"], timeout=60)
                response.raise_for_status()
                data = response.json()
                all_products.extend(data.get("value", []))
                
            return all_products
            
        except requests.exceptions.Timeout:
            return all_products
        except requests.exceptions.HTTPError:
            return all_products
            
    def download_product(self, product_id, product_name, output_dir, callback=None):
        """제품 다운로드"""
        if not self.access_token:
            self.get_access_token()
            
        download_url = f"https://zipper.dataspace.copernicus.eu/odata/v1/Products({product_id})/$value"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        zip_path = Path(output_dir) / f"{product_name}.zip"
        safe_path = Path(output_dir) / f"{product_name}.SAFE"
        
        if safe_path.exists():
            if callback:
                callback(f"  → 이미 존재: {product_name[:40]}...")
            return True
            
        try:
            session = requests.Session()
            session.headers.update(headers)
            
            response = session.get(download_url, stream=True, allow_redirects=True, timeout=60)
            
            if response.status_code == 401:
                self.get_access_token()
                session.headers.update({"Authorization": f"Bearer {self.access_token}"})
                response = session.get(download_url, stream=True, allow_redirects=True, timeout=60)
                
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(zip_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if self.stop_flag:
                        f.close()
                        zip_path.unlink()
                        return False
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if callback and total_size > 0:
                            percent = (downloaded / total_size) * 100
                            callback(f"  다운로드 중: {percent:.1f}%", update_progress=True)
            
            # 압축 해제
            if callback:
                callback("  압축 해제 중...")
            try:
                with zipfile.ZipFile(zip_path, 'r') as zf:
                    zf.extractall(output_dir)
                zip_path.unlink()
                if callback:
                    callback(f"  ✓ 완료: {product_name[:40]}...")
                return True
            except zipfile.BadZipFile:
                zip_path.unlink()
                return False
                
        except Exception as e:
            if zip_path.exists():
                zip_path.unlink()
            if callback:
                callback(f"  ✗ 실패: {str(e)[:50]}")
            return False


class SentinelDownloaderGUI:
    """Sentinel-2 다운로드 GUI"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Sentinel-2 영상 다운로드")
        self.root.geometry("700x800")
        self.root.resizable(True, True)
        
        self.downloader = None
        self.download_thread = None
        self.is_running = False
        
        self.setup_ui()
        
    def setup_ui(self):
        """UI 구성"""
        # 메인 프레임
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # ===== 1. 계정 정보 =====
        account_frame = ttk.LabelFrame(main_frame, text="CDSE 계정", padding="5")
        account_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(account_frame, text="이메일:").grid(row=0, column=0, sticky=tk.W, padx=5)
        self.email_var = tk.StringVar(value="lkj8151@gmail.com")
        ttk.Entry(account_frame, textvariable=self.email_var, width=40).grid(row=0, column=1, padx=5, pady=2)
        
        ttk.Label(account_frame, text="비밀번호:").grid(row=1, column=0, sticky=tk.W, padx=5)
        self.password_var = tk.StringVar(value="Hz#+!sjcw%gbW3~")
        ttk.Entry(account_frame, textvariable=self.password_var, width=40, show="*").grid(row=1, column=1, padx=5, pady=2)
        
        # ===== 2. 관심 영역 설정 =====
        roi_frame = ttk.LabelFrame(main_frame, text="관심 영역 (ROI)", padding="5")
        roi_frame.pack(fill=tk.X, pady=5)
        
        # ROI 방식 선택
        self.roi_method = tk.StringVar(value="shapefile")
        ttk.Radiobutton(roi_frame, text="Shapefile", variable=self.roi_method, 
                       value="shapefile", command=self.toggle_roi_method).grid(row=0, column=0, padx=5)
        ttk.Radiobutton(roi_frame, text="좌표 입력", variable=self.roi_method, 
                       value="coordinates", command=self.toggle_roi_method).grid(row=0, column=1, padx=5)
        
        # Shapefile 선택
        self.shp_frame = ttk.Frame(roi_frame)
        self.shp_frame.grid(row=1, column=0, columnspan=3, sticky=tk.EW, pady=5)
        
        ttk.Label(self.shp_frame, text="SHP 파일:").pack(side=tk.LEFT, padx=5)
        self.shp_path_var = tk.StringVar()
        ttk.Entry(self.shp_frame, textvariable=self.shp_path_var, width=45).pack(side=tk.LEFT, padx=5)
        ttk.Button(self.shp_frame, text="찾아보기", command=self.browse_shapefile).pack(side=tk.LEFT, padx=5)
        
        # 좌표 입력 (Bounding Box)
        self.coord_frame = ttk.Frame(roi_frame)
        self.coord_frame.grid(row=2, column=0, columnspan=3, sticky=tk.EW, pady=5)
        
        coord_labels = [("최소 경도:", "min_lon", "128.66"), 
                       ("최대 경도:", "max_lon", "128.69"),
                       ("최소 위도:", "min_lat", "35.30"), 
                       ("최대 위도:", "max_lat", "35.34")]
        
        self.coord_vars = {}
        for i, (label, key, default) in enumerate(coord_labels):
            ttk.Label(self.coord_frame, text=label).grid(row=i//2, column=(i%2)*2, padx=5, pady=2)
            self.coord_vars[key] = tk.StringVar(value=default)
            ttk.Entry(self.coord_frame, textvariable=self.coord_vars[key], width=12).grid(
                row=i//2, column=(i%2)*2+1, padx=5, pady=2)
        
        self.coord_frame.grid_remove()  # 초기에는 숨김
        
        # ===== 3. 기간 설정 =====
        date_frame = ttk.LabelFrame(main_frame, text="검색 기간", padding="5")
        date_frame.pack(fill=tk.X, pady=5)
        
        # 연도 선택
        ttk.Label(date_frame, text="연도:").grid(row=0, column=0, sticky=tk.W, padx=5)
        year_select_frame = ttk.Frame(date_frame)
        year_select_frame.grid(row=0, column=1, columnspan=3, sticky=tk.W, padx=5)
        
        self.year_vars = {}
        current_year = date.today().year
        years = list(range(2015, current_year + 1))  # Sentinel-2는 2015년부터
        
        for i, year in enumerate(years):
            var = tk.BooleanVar(value=(year >= 2023))  # 2023년부터 기본 선택
            self.year_vars[year] = var
            ttk.Checkbutton(year_select_frame, text=str(year), variable=var).grid(
                row=i//6, column=i%6, padx=2)
        
        # 전체 선택/해제 버튼
        btn_frame = ttk.Frame(date_frame)
        btn_frame.grid(row=1, column=1, sticky=tk.W, padx=5, pady=2)
        ttk.Button(btn_frame, text="전체 선택", command=lambda: self.select_all_years(True)).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="전체 해제", command=lambda: self.select_all_years(False)).pack(side=tk.LEFT, padx=2)
        
        # 월 선택
        ttk.Label(date_frame, text="월:").grid(row=2, column=0, sticky=tk.W, padx=5)
        month_select_frame = ttk.Frame(date_frame)
        month_select_frame.grid(row=2, column=1, columnspan=3, sticky=tk.W, padx=5)
        
        self.month_vars = {}
        for i in range(1, 13):
            var = tk.BooleanVar(value=(4 <= i <= 10))  # 4~10월 기본 선택
            self.month_vars[i] = var
            ttk.Checkbutton(month_select_frame, text=f"{i}월", variable=var).grid(row=0, column=i-1, padx=2)
        
        # ===== 4. 구름량 설정 =====
        cloud_frame = ttk.LabelFrame(main_frame, text="구름량 설정", padding="5")
        cloud_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(cloud_frame, text="최대 구름량 (%):").pack(side=tk.LEFT, padx=5)
        self.cloud_var = tk.IntVar(value=20)
        cloud_scale = ttk.Scale(cloud_frame, from_=0, to=100, variable=self.cloud_var, 
                               orient=tk.HORIZONTAL, length=300)
        cloud_scale.pack(side=tk.LEFT, padx=5)
        self.cloud_label = ttk.Label(cloud_frame, text="20%")
        self.cloud_label.pack(side=tk.LEFT, padx=5)
        cloud_scale.configure(command=self.update_cloud_label)
        
        # ===== 5. 저장 경로 =====
        save_frame = ttk.LabelFrame(main_frame, text="저장 경로", padding="5")
        save_frame.pack(fill=tk.X, pady=5)
        
        self.save_path_var = tk.StringVar(value=r"C:\project\ERO_WQ\녹조\위성자료\센티넬")
        ttk.Entry(save_frame, textvariable=self.save_path_var, width=55).pack(side=tk.LEFT, padx=5)
        ttk.Button(save_frame, text="찾아보기", command=self.browse_save_folder).pack(side=tk.LEFT, padx=5)
        
        # ===== 6. 옵션 =====
        option_frame = ttk.LabelFrame(main_frame, text="옵션", padding="5")
        option_frame.pack(fill=tk.X, pady=5)
        
        self.skip_existing_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(option_frame, text="이미 다운로드된 날짜 건너뛰기", 
                       variable=self.skip_existing_var).pack(side=tk.LEFT, padx=5)
        
        self.auto_unzip_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(option_frame, text="자동 압축 해제", 
                       variable=self.auto_unzip_var).pack(side=tk.LEFT, padx=5)
        
        # ===== 7. 실행 버튼 =====
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        
        self.search_btn = ttk.Button(btn_frame, text="검색", command=self.start_search)
        self.search_btn.pack(side=tk.LEFT, padx=5)
        
        self.download_btn = ttk.Button(btn_frame, text="다운로드", command=self.start_download, state=tk.DISABLED)
        self.download_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = ttk.Button(btn_frame, text="중지", command=self.stop_process, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)
        
        # 진행률
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(btn_frame, variable=self.progress_var, 
                                           maximum=100, length=200)
        self.progress_bar.pack(side=tk.LEFT, padx=10)
        
        self.status_label = ttk.Label(btn_frame, text="대기 중")
        self.status_label.pack(side=tk.LEFT, padx=5)
        
        # ===== 8. 로그 출력 =====
        log_frame = ttk.LabelFrame(main_frame, text="로그", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # 검색 결과 저장
        self.search_results = []
        
    def toggle_roi_method(self):
        """ROI 입력 방식 전환"""
        if self.roi_method.get() == "shapefile":
            self.shp_frame.grid()
            self.coord_frame.grid_remove()
        else:
            self.shp_frame.grid_remove()
            self.coord_frame.grid()
            
    def browse_shapefile(self):
        """Shapefile 선택"""
        filepath = filedialog.askopenfilename(
            title="Shapefile 선택",
            filetypes=[("Shapefile", "*.shp"), ("모든 파일", "*.*")]
        )
        if filepath:
            self.shp_path_var.set(filepath)
            
    def browse_save_folder(self):
        """저장 폴더 선택"""
        folder = filedialog.askdirectory(title="저장 폴더 선택")
        if folder:
            self.save_path_var.set(folder)
            
    def select_all_years(self, select):
        """연도 전체 선택/해제"""
        for var in self.year_vars.values():
            var.set(select)
            
    def update_cloud_label(self, value):
        """구름량 레이블 업데이트"""
        self.cloud_label.config(text=f"{int(float(value))}%")
        
    def log(self, message):
        """로그 출력"""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        
    def get_footprint_wkt(self):
        """ROI의 WKT 문자열 반환"""
        if self.roi_method.get() == "shapefile":
            if not HAS_GEOPANDAS:
                raise Exception("geopandas가 설치되지 않았습니다. pip install geopandas")
                
            shp_path = self.shp_path_var.get()
            if not shp_path or not os.path.exists(shp_path):
                raise Exception("Shapefile을 선택해주세요.")
                
            gdf = gpd.read_file(shp_path)
            if gdf.crs is None or gdf.crs.to_epsg() != 4326:
                gdf = gdf.to_crs('EPSG:4326')
            footprint = gdf.geometry.unary_union
            return footprint.wkt
        else:
            # 좌표로 Bounding Box 생성
            try:
                min_lon = float(self.coord_vars['min_lon'].get())
                max_lon = float(self.coord_vars['max_lon'].get())
                min_lat = float(self.coord_vars['min_lat'].get())
                max_lat = float(self.coord_vars['max_lat'].get())
            except ValueError:
                raise Exception("좌표를 올바르게 입력해주세요.")
                
            # WKT POLYGON 생성
            wkt = f"POLYGON(({min_lon} {min_lat}, {max_lon} {min_lat}, {max_lon} {max_lat}, {min_lon} {max_lat}, {min_lon} {min_lat}))"
            return wkt
            
    def get_selected_years(self):
        """선택된 연도 목록"""
        return [year for year, var in self.year_vars.items() if var.get()]
        
    def get_selected_months(self):
        """선택된 월 목록"""
        return [month for month, var in self.month_vars.items() if var.get()]
        
    def get_existing_dates(self):
        """기존 다운로드된 날짜 목록"""
        existing_dates = set()
        download_dir = Path(self.save_path_var.get())
        
        if not download_dir.exists():
            return existing_dates
            
        date_pattern = re.compile(r'S2[ABC]_MSIL2A_(\d{8})T')
        
        for item in download_dir.iterdir():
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
        
    def extract_sensing_date(self, product_name):
        """제품명에서 촬영 날짜 추출"""
        date_pattern = re.compile(r'S2[ABC]_MSIL2A_(\d{8})T')
        match = date_pattern.search(product_name)
        if match:
            return datetime.strptime(match.group(1), '%Y%m%d').date()
        return None
        
    def start_search(self):
        """검색 시작"""
        if self.is_running:
            return
            
        self.search_results = []
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)
        
        # 입력 검증
        selected_years = self.get_selected_years()
        selected_months = self.get_selected_months()
        
        if not selected_years:
            messagebox.showerror("오류", "연도를 선택해주세요.")
            return
        if not selected_months:
            messagebox.showerror("오류", "월을 선택해주세요.")
            return
            
        try:
            footprint_wkt = self.get_footprint_wkt()
        except Exception as e:
            messagebox.showerror("오류", str(e))
            return
            
        # 검색 시작
        self.is_running = True
        self.search_btn.config(state=tk.DISABLED)
        self.download_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_label.config(text="검색 중...")
        
        thread = threading.Thread(target=self._search_thread, 
                                 args=(footprint_wkt, selected_years, selected_months))
        thread.daemon = True
        thread.start()
        
    def _search_thread(self, footprint_wkt, selected_years, selected_months):
        """검색 스레드"""
        try:
            self.downloader = CDSEDownloader(self.email_var.get(), self.password_var.get())
            
            self.root.after(0, lambda: self.log("CDSE 인증 중..."))
            self.downloader.get_access_token()
            self.root.after(0, lambda: self.log("✓ 인증 성공"))
            
            # 검색 기간 계산
            min_year = min(selected_years)
            max_year = max(selected_years)
            start_date = f"{min_year}-01-01"
            end_date = f"{max_year}-12-31"
            
            max_cloud = self.cloud_var.get()
            
            self.root.after(0, lambda: self.log(f"\n검색 조건:"))
            self.root.after(0, lambda: self.log(f"  연도: {selected_years}"))
            self.root.after(0, lambda: self.log(f"  월: {selected_months}"))
            self.root.after(0, lambda: self.log(f"  구름량: {max_cloud}% 이하"))
            self.root.after(0, lambda: self.log(f"\n영상 검색 시작..."))
            
            # 검색
            products = self.downloader.search_products(
                footprint_wkt, start_date, end_date, max_cloud,
                callback=lambda msg: self.root.after(0, lambda m=msg: self.log(m))
            )
            
            if self.downloader.stop_flag:
                self.root.after(0, lambda: self.log("\n검색이 중지되었습니다."))
                return
                
            # 연도/월 필터링
            existing_dates = self.get_existing_dates() if self.skip_existing_var.get() else set()
            
            filtered_products = []
            for product in products:
                name = product.get("Name", "")
                sensing_date = self.extract_sensing_date(name)
                
                if not sensing_date:
                    continue
                if sensing_date.year not in selected_years:
                    continue
                if sensing_date.month not in selected_months:
                    continue
                if sensing_date in existing_dates:
                    continue
                    
                # 구름량 추출
                cloud_cover = None
                for attr in product.get("Attributes", []):
                    if attr.get("Name") == "cloudCover":
                        cloud_cover = attr.get("Value")
                        break
                        
                filtered_products.append({
                    "id": product["Id"],
                    "name": name.replace(".SAFE", ""),
                    "date": sensing_date,
                    "cloud_cover": cloud_cover
                })
                
            # 날짜순 정렬
            filtered_products.sort(key=lambda x: x["date"], reverse=True)
            self.search_results = filtered_products
            
            self.root.after(0, lambda: self.log(f"\n검색 완료:"))
            self.root.after(0, lambda: self.log(f"  전체 검색: {len(products)}개"))
            self.root.after(0, lambda: self.log(f"  필터 후: {len(filtered_products)}개"))
            
            if filtered_products:
                self.root.after(0, lambda: self.log(f"\n다운로드 대상:"))
                for i, p in enumerate(filtered_products[:10], 1):
                    cloud = f"{p['cloud_cover']:.1f}%" if p['cloud_cover'] is not None else "N/A"
                    self.root.after(0, lambda i=i, p=p, c=cloud: self.log(f"  {i}. {p['date']} (구름: {c})"))
                if len(filtered_products) > 10:
                    self.root.after(0, lambda: self.log(f"  ... 외 {len(filtered_products)-10}개"))
                    
            self.root.after(0, self._search_complete)
            
        except Exception as e:
            self.root.after(0, lambda: self.log(f"\n✗ 오류 발생: {e}"))
            self.root.after(0, self._search_complete)
            
    def _search_complete(self):
        """검색 완료 처리"""
        self.is_running = False
        self.search_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        
        if self.search_results:
            self.download_btn.config(state=tk.NORMAL)
            self.status_label.config(text=f"{len(self.search_results)}개 발견")
        else:
            self.status_label.config(text="검색 완료 (결과 없음)")
            
    def start_download(self):
        """다운로드 시작"""
        if self.is_running or not self.search_results:
            return
            
        save_path = self.save_path_var.get()
        if not save_path:
            messagebox.showerror("오류", "저장 경로를 선택해주세요.")
            return
            
        # 폴더 생성
        Path(save_path).mkdir(parents=True, exist_ok=True)
        
        self.is_running = True
        self.search_btn.config(state=tk.DISABLED)
        self.download_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_label.config(text="다운로드 중...")
        self.progress_var.set(0)
        
        if self.downloader:
            self.downloader.stop_flag = False
            
        thread = threading.Thread(target=self._download_thread, args=(save_path,))
        thread.daemon = True
        thread.start()
        
    def _download_thread(self, save_path):
        """다운로드 스레드"""
        total = len(self.search_results)
        success = 0
        fail = 0
        
        self.root.after(0, lambda: self.log(f"\n다운로드 시작 (총 {total}개)"))
        self.root.after(0, lambda: self.log("-" * 50))
        
        for i, product in enumerate(self.search_results, 1):
            if self.downloader.stop_flag:
                break
                
            self.root.after(0, lambda i=i, p=product: self.log(f"\n({i}/{total}) {p['name'][:50]}..."))
            
            # 진행률 업데이트
            progress = (i - 1) / total * 100
            self.root.after(0, lambda p=progress: self.progress_var.set(p))
            
            result = self.downloader.download_product(
                product["id"], product["name"], save_path,
                callback=lambda msg, update_progress=False: self.root.after(0, lambda m=msg: self.log(m))
            )
            
            if result:
                success += 1
            else:
                fail += 1
                
        # 완료
        self.root.after(0, lambda: self.progress_var.set(100))
        self.root.after(0, lambda: self.log(f"\n{'='*50}"))
        self.root.after(0, lambda: self.log(f"다운로드 완료"))
        self.root.after(0, lambda: self.log(f"  성공: {success}개"))
        self.root.after(0, lambda: self.log(f"  실패: {fail}개"))
        self.root.after(0, lambda: self.log(f"  저장 위치: {save_path}"))
        
        self.root.after(0, self._download_complete)
        
    def _download_complete(self):
        """다운로드 완료 처리"""
        self.is_running = False
        self.search_btn.config(state=tk.NORMAL)
        self.download_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.status_label.config(text="완료")
        
    def stop_process(self):
        """작업 중지"""
        if self.downloader:
            self.downloader.stop_flag = True
        self.status_label.config(text="중지 중...")
        self.log("\n중지 요청됨...")
        
    def run(self):
        """GUI 실행"""
        self.root.mainloop()


if __name__ == "__main__":
    app = SentinelDownloaderGUI()
    app.run()
