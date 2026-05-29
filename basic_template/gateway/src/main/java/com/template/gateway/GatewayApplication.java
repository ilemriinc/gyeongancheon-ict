package com.template.gateway;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;

/**
 * 전자정부 표준프레임워크 4.2.0 기반 API Gateway
 *
 * 역할:
 *  - Spring Security 인증/인가
 *  - XSS / SQL Injection 방어 필터
 *  - 세션 관리 (동시 로그인 제한)
 *  - 감사 로그 기록
 *  - 인증된 요청 → Node.js 서버 프록시
 */
@SpringBootApplication
@EnableAsync  // AuditLogService 비동기 처리
public class GatewayApplication {

    public static void main(String[] args) {
        SpringApplication.run(GatewayApplication.class, args);
    }
}
