package com.template.gateway.handler;

import com.template.gateway.audit.AuditLogService;
import com.template.gateway.security.EgovUserVO;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.core.Authentication;
import org.springframework.security.web.authentication.AuthenticationSuccessHandler;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;

@Slf4j
@RequiredArgsConstructor
public class LoginSuccessHandler implements AuthenticationSuccessHandler {

    private final AuditLogService auditLogService;

    @Override
    public void onAuthenticationSuccess(HttpServletRequest request,
                                        HttpServletResponse response,
                                        Authentication authentication) throws IOException {

        EgovUserVO userVO = (EgovUserVO) authentication.getPrincipal();
        String clientIp = getClientIp(request);

        log.info("[Login] SUCCESS userId={}, ip={}", userVO.getUserId(), clientIp);
        auditLogService.log(AuditLogService.ACTION_LOGIN_SUCCESS, userVO.getUserId(), clientIp, "Login success");

        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write("""
                {"result":"success","userId":"%s","userNm":"%s","role":"%s"}
                """.formatted(userVO.getUserId(), userVO.getUserNm(), userVO.getUserRole()));
    }

    private String getClientIp(HttpServletRequest request) {
        String ip = request.getHeader("X-Forwarded-For");
        if (ip == null || ip.isEmpty()) ip = request.getRemoteAddr();
        return ip;
    }
}
