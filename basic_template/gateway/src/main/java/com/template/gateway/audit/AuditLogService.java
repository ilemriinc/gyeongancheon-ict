package com.template.gateway.audit;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;

@Slf4j
@Service
@RequiredArgsConstructor
public class AuditLogService {

    public static final String ACTION_LOGIN_SUCCESS = "LOGIN_SUCCESS";
    public static final String ACTION_LOGIN_FAIL    = "LOGIN_FAIL";
    public static final String ACTION_LOGOUT        = "LOGOUT";
    public static final String ACTION_ACCESS        = "ACCESS";
    public static final String ACTION_PERSONAL_INFO = "PERSONAL_INFO_ACCESS";

    private final JdbcTemplate jdbcTemplate;

    private static final String INSERT_AUDIT_SQL = """
            INSERT INTO tb_audit_log
              (action_type, user_id, client_ip, description, created_dt)
            VALUES (?, ?, ?, ?, ?)
            """;

    @Async
    public void log(String actionType, String userId, String clientIp, String description) {
        try {
            jdbcTemplate.update(INSERT_AUDIT_SQL,
                actionType, userId, clientIp, description, LocalDateTime.now()
            );
            log.debug("[AuditLog] action={}, user={}, ip={}", actionType, userId, clientIp);
        } catch (Exception e) {
            log.error("[AuditLog] Failed to save audit log: {}", e.getMessage());
        }
    }
}
