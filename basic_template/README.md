# 기본 템플릿 (Basic Template)

> React + 전자정부 프레임워크 4.2.0 + Node.js (Fastify) 기반 정부납품용 모노레포 템플릿

---

## 📁 프로젝트 구조

```
basic_template/
├── frontend/          # React + Vite (UI)
├── gateway/           # 전자정부 프레임워크 4.2.0 (보안 게이트웨이)
├── server/            # Node.js + Fastify (비즈니스 로직)
├── shared/            # 공통 타입 및 유틸리티
├── docker-compose.yml
├── turbo.json
├── .env.example
└── package.json
```

---

## 🔄 요청 흐름

```
브라우저(React :5173)
    ↓
전자정부 Gateway (:8080)   ← 인증/보안 필터
    ↓
Node.js Server (:3000)     ← 비즈니스 로직 / DB
    ↓
PostgreSQL (:5432)
```

---

## 🚀 빠른 시작

### 1. 환경 변수 설정
```bash
cp .env.example .env
# .env 파일 수정
```

### 2. 의존성 설치 및 개발 서버 실행
```bash
# 루트에서 전체 의존성 설치
npm install

# 전체 개발 서버 동시 실행 (turbo)
npm run dev

# 개별 실행
npm run dev:frontend    # React (포트 5173)
npm run dev:server      # Node.js (포트 3000)
npm run dev:gateway     # 전자정부 (포트 8080) - Java/Maven 필요
```

### 3. Docker로 전체 실행
```bash
docker-compose up -d
```

---

## 🛠 기술 스택

| 구분 | 기술 | 버전 |
|------|------|------|
| Frontend | React + Vite | 18.x / 5.x |
| Gateway | 전자정부 표준프레임워크 | 4.2.0 |
| Server | Node.js + Fastify | 18+ / 4.x |
| DB | PostgreSQL | 16 |
| 빌드 | Turborepo | 2.x |

---

## 📌 API 문서

- Swagger UI: `http://localhost:3000/docs`
- 헬스 체크: `http://localhost:3000/health`

---

## 📋 개발 가이드

- 새 API 추가: `server/src/routes/` 에 라우터 파일 생성
- 새 페이지 추가: `frontend/src/pages/` 에 컴포넌트 생성
- 공통 타입 추가: `shared/types/` 에 정의
