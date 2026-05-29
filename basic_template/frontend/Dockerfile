# React 빌드만 수행 (Apache가 서빙)
FROM node:20-alpine AS builder

WORKDIR /app

COPY package.json ./
RUN npm install

COPY . .
RUN npm run build

# 빌드 결과물을 공유 볼륨에 복사
FROM alpine:latest
COPY --from=builder /app/dist /dist
CMD ["sh", "-c", "cp -r /dist/* /output/ && echo '빌드 완료'"]
