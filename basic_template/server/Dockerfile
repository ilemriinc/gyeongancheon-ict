# Node.js + Python 환경
FROM node:20-slim

# Python + GDAL 관련 패키지 설치
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    gdal-bin \
    libgdal-dev \
    python3-gdal \
    libgeos-dev \
    libproj-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Node.js 패키지 설치
COPY package.json ./
RUN npm install

# 소스코드 복사
COPY src/ ./src/

# Linux용 venv 생성 및 패키지 설치
RUN python3 -m venv /app/venv
RUN /app/venv/bin/pip install \
    numpy \
    rasterio \
    geopandas \
    shapely \
    pyproj \
    fiona \
    Pillow \
    requests

# sentinel_data 폴더 생성
RUN mkdir -p /data/sentinel_data/raw \
             /data/sentinel_data/processed \
             /data/sentinel_data/preview

EXPOSE 3000

CMD ["node", "src/app.js"]
