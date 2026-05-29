package com.template.gateway.handler;

import com.template.gateway.audit.AuditLogService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.core.Authentication;
import org.springframework.security.web.authentication.logout.LogoutSuccessHandler;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;

@Slf4j
@RequiredArgsConstructor
public class LogoutSuccessHandlerImpl implements LogoutSuccessHandler {

    private final AuditLogService auditLogService;

    @Override
    public void onLogoutSuccess(HttpServletRequest request,
                                HttpServletResponse response,
                                Authentication authentication) throws IOException {

        String userId   = authentication != null ? authentication.getName() : "unknown";
        String clientIp = getClientIp(request);

        log.info("[Logout] userId={}, ip={}", userId, clientIp);
        auditLogService.log(AuditLogService.ACTION_LOGOUT, userId, clientIp, "Logout");

        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write(
                "{\"result\":\"success\",\"message\":\"Logged out successfully.\"}"
        );
    }

    private String getClientIp(HttpServletRequest request) {
        String ip = request.getHeader("X-Forwarded-For");
        if (ip == null || ip.isEmpty()) ip = request.getRemoteAddr();
        return ip;
    }
}
