-- =====================================================
-- 기본 템플릿 DB 초기화 SQL (PostgreSQL)
-- 전자정부 표준프레임워크 4.2.0 기준
-- =====================================================

-- 사용자 테이블
CREATE TABLE IF NOT EXISTS tb_user (
    user_id         VARCHAR(20)  PRIMARY KEY,           -- 사용자 ID
    user_nm         VARCHAR(50)  NOT NULL,               -- 사용자명
    password        VARCHAR(100) NOT NULL,               -- BCrypt 암호화 비밀번호
    user_role       VARCHAR(20)  NOT NULL DEFAULT 'ROLE_USER', -- 권한
    orgnzt_id       VARCHAR(20),                         -- 소속 기관 ID
    dept_nm         VARCHAR(100),                        -- 부서명
    email_addr      VARCHAR(100),                        -- 이메일
    account_lock    BOOLEAN      NOT NULL DEFAULT FALSE, -- 계정 잠금 여부
    login_fail_cnt  INT          NOT NULL DEFAULT 0,     -- 로그인 실패 횟수
    last_login_dt   TIMESTAMP,                           -- 마지막 로그인 일시
    created_dt      TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_dt      TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- 감사 로그 테이블 (행안부 의무 - 접속/접근 이력 3년 보관)
CREATE TABLE IF NOT EXISTS tb_audit_log (
    log_id          BIGSERIAL    PRIMARY KEY,
    action_type     VARCHAR(30)  NOT NULL,   -- LOGIN_SUCCESS, LOGIN_FAIL, LOGOUT, ACCESS 등
    user_id         VARCHAR(20),             -- 사용자 ID (null 허용 - 미인증 접근)
    client_ip       VARCHAR(45)  NOT NULL,   -- 클라이언트 IP (IPv6 포함 45자)
    description     VARCHAR(500),            -- 상세 내용
    created_dt      TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- 감사 로그 인덱스 (조회 성능)
CREATE INDEX IF NOT EXISTS idx_audit_log_user_id    ON tb_audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_created_dt ON tb_audit_log(created_dt);
CREATE INDEX IF NOT EXISTS idx_audit_log_action     ON tb_audit_log(action_type);

-- 기본 관리자 계정 (비밀번호: admin1234 → BCrypt 해시)
-- 실제 운영 시 반드시 변경 필요
INSERT INTO tb_user (user_id, user_nm, password, user_role, orgnzt_id, dept_nm, email_addr)
VALUES (
    'admin',
    '시스템관리자',
    '$2b$10$bpmsotaMJoNLgcDm78TmS.zgHPmNY/iRSiE687ds7ssQ7UrWrRF6i', -- admin1234
    'ROLE_ADMIN',
    'ORG001',
    '정보화팀',
    'admin@template.go.kr'
) ON CONFLICT (user_id) DO NOTHING;
