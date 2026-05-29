package com.template.gateway.controller;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.security.core.Authentication;
import org.springframework.util.StreamUtils;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Enumeration;

/**
 * Node.js 프록시 컨트롤러
 *
 * 동작 흐름:
 *   React(5173) → Gateway(8080) → [Spring Security 인증] → Node.js(3000)
 *
 * /api/** 요청을 Node.js 서버로 그대로 전달
 * - 인증된 사용자 정보를 X-User-Id, X-User-Role 헤더로 추가
 * - 원본 요청의 메서드, 헤더, 바디 유지
 */
@Slf4j
@RestController
public class ProxyController {

    @Value("${nodejs.server.url:http://localhost:3000}")
    private String nodeServerUrl;

    @Value("${nodejs.server.timeout:30000}")
    private int timeout;

    /**
     * /api/** 모든 요청을 Node.js로 프록시
     */
    @RequestMapping("/api/**")
    public void proxy(HttpServletRequest request,
                      HttpServletResponse response,
                      Authentication authentication) throws IOException {

        String requestUri  = request.getRequestURI();
        String queryString = request.getQueryString();
        String targetUrl   = nodeServerUrl + requestUri
                           + (queryString != null ? "?" + queryString : "");

        log.debug("[Proxy] {} {} -> {}", request.getMethod(), requestUri, targetUrl);

        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(targetUrl).openConnection();
            conn.setRequestMethod(request.getMethod());
            conn.setConnectTimeout(timeout);
            conn.setReadTimeout(timeout);
            conn.setDoOutput(true);
            conn.setDoInput(true);

            // ── 원본 헤더 복사 ──────────────────────────────
            Enumeration<String> headerNames = request.getHeaderNames();
            while (headerNames != null && headerNames.hasMoreElements()) {
                String name = headerNames.nextElement();
                if (name.equalsIgnoreCase("host") ||
                    name.equalsIgnoreCase("transfer-encoding") ||
                    name.equalsIgnoreCase("connection")) {
                    continue;
                }
                conn.setRequestProperty(name, request.getHeader(name));
            }

            // ── 인증 사용자 정보 헤더 추가 ─────────────────
            if (authentication != null && authentication.isAuthenticated()) {
                conn.setRequestProperty("X-User-Id",   authentication.getName());
                conn.setRequestProperty("X-User-Role",
                    authentication.getAuthorities().iterator().next().getAuthority());
                log.debug("[Proxy] 인증 헤더 추가: userId={}", authentication.getName());
            }

            // ── 요청 바디 전달 ──────────────────────────────
            String method = request.getMethod().toUpperCase();
            if ("POST".equals(method) || "PUT".equals(method) || "PATCH".equals(method)) {
                try (InputStream in  = request.getInputStream();
                     OutputStream out = conn.getOutputStream()) {
                    StreamUtils.copy(in, out);
                }
            }

            // ── Node.js 응답 → 클라이언트 응답 ────────────
            int statusCode = conn.getResponseCode();
            response.setStatus(statusCode);

            conn.getHeaderFields().forEach((name, values) -> {
                if (name == null) return;
                String lower = name.toLowerCase();
                if (lower.equals("transfer-encoding") || lower.equals("connection")) return;
                values.forEach(v -> response.addHeader(name, v));
            });

            InputStream responseStream = statusCode >= 400
                    ? conn.getErrorStream() : conn.getInputStream();

            if (responseStream != null) {
                try (OutputStream out = response.getOutputStream()) {
                    StreamUtils.copy(responseStream, out);
                }
            }

        } catch (Exception e) {
            log.error("[Proxy] 오류: {} {} - {}", request.getMethod(), targetUrl, e.getMessage());
            response.setStatus(HttpStatus.BAD_GATEWAY.value());
            response.setContentType(MediaType.APPLICATION_JSON_VALUE);
            response.setCharacterEncoding("UTF-8");
            response.getWriter().write(
                "{\"result\":\"fail\",\"message\":\"Node.js 서버 연결 실패: " + e.getMessage() + "\"}"
            );
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /**
     * 게이트웨이 헬스체크
     */
    @RequestMapping("/health")
    public ResponseEntity<String> health() {
        return ResponseEntity.ok("{\"status\":\"UP\",\"service\":\"egov-gateway\"}");
    }
}
