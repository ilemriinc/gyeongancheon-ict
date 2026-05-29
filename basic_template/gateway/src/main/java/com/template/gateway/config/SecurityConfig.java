package com.template.gateway.config;

import com.template.gateway.audit.AuditLogService;
import com.template.gateway.handler.LoginFailureHandler;
import com.template.gateway.handler.LoginSuccessHandler;
import com.template.gateway.handler.LogoutSuccessHandlerImpl;
import com.template.gateway.security.EgovUserDetailsService;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.authentication.builders.AuthenticationManagerBuilder;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.annotation.web.configuration.WebSecurityConfigurerAdapter;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.session.HttpSessionEventPublisher;
import org.springframework.web.cors.CorsConfigurationSource;

/**
 * Spring Security 핵심 설정
 * ① 로그인/로그아웃 처리
 * ② CSRF 방어
 * ③ 세션 관리 (동시 로그인 제한)
 * ④ URL 접근 권한 설정
 */
@Configuration
@EnableWebSecurity
@RequiredArgsConstructor
public class SecurityConfig extends WebSecurityConfigurerAdapter {

    private final EgovUserDetailsService userDetailsService;
    private final AuditLogService auditLogService;
    private final CorsConfigurationSource corsConfigurationSource;

    /* ── 비밀번호 암호화 (BCrypt) ────────────────────────── */
    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    /* ── 세션 이벤트 발행 (동시 로그인 제한에 필요) ─────── */
    @Bean
    public HttpSessionEventPublisher httpSessionEventPublisher() {
        return new HttpSessionEventPublisher();
    }

    /* ── 사용자 인증 설정 ────────────────────────────────── */
    @Override
    protected void configure(AuthenticationManagerBuilder auth) throws Exception {
        auth.userDetailsService(userDetailsService)
            .passwordEncoder(passwordEncoder());
    }

    /* ── HTTP 보안 설정 ─────────────────────────────────── */
    @Override
    protected void configure(HttpSecurity http) throws Exception {
        http
            /* ① CORS 설정 (React 개발서버 허용) */
            .cors().configurationSource(corsConfigurationSource)
            .and()

            /* ② URL 접근 권한 */
            .authorizeRequests()
                .antMatchers(
                    "/login",
                    "/login-process",   // 로그인 처리 URL
                    "/login-error",
                    "/logout",          // 로그아웃
                    "/health",
                    "/css/**", "/js/**", "/images/**"
                ).permitAll()
                .antMatchers("/admin/**").hasRole("ADMIN")
                .anyRequest().authenticated()
            .and()

            /* ② 로그인 설정 */
            .formLogin()
                .loginPage("/login")
                .loginProcessingUrl("/login-process")
                .usernameParameter("userId")
                .passwordParameter("password")
                .successHandler(new LoginSuccessHandler(auditLogService))
                .failureHandler(new LoginFailureHandler(auditLogService))
            .and()

            /* ③ 로그아웃 설정 */
            .logout()
                .logoutUrl("/logout")
                .logoutSuccessHandler(new LogoutSuccessHandlerImpl(auditLogService))
                .invalidateHttpSession(true)
                .deleteCookies("JSESSIONID")
            .and()

            /* ④ CSRF 방어 (기본 활성화 - REST API / 로그인 경로 예외) */
            .csrf()
                .ignoringAntMatchers(
                    "/login-process",   // React SPA form 로그인
                    "/logout",          // React SPA 로그아웃
                    "/api/**"           // Node.js 프록시 API
                )
            .and()

            /* ⑤ 세션 관리 - 동시 로그인 제한 */
            .sessionManagement()
                .maximumSessions(1)                    // 동시 로그인 1개로 제한
                .maxSessionsPreventsLogin(false)       // false = 나중 로그인이 기존 세션 만료
                .expiredUrl("/login?expired=true")
            .and()
                .sessionFixation().changeSessionId()  // 세션 고정 공격 방어
            .and()

            /* ⑥ 보안 헤더 */
            .headers()
                .frameOptions().sameOrigin()
                .contentTypeOptions()
                .and()
                .httpStrictTransportSecurity()
                    .includeSubDomains(true)
                    .maxAgeInSeconds(31536000);
    }
}
