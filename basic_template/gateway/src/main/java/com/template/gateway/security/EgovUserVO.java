package com.template.gateway.security;

import lombok.Getter;
import lombok.Setter;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;

import java.util.Collection;
import java.util.List;

/**
 * 전자정부 표준 사용자 VO
 * - UserDetails 구현으로 Spring Security와 통합
 * - 행안부 전자정부 공통컴포넌트 표준 필드 포함
 */
@Getter
@Setter
public class EgovUserVO implements UserDetails {

    private String userId;           // 사용자 ID
    private String userNm;           // 사용자명
    private String password;         // 암호화된 비밀번호 (BCrypt)
    private String userRole;         // 권한 (ROLE_ADMIN, ROLE_USER 등)
    private String orgnztId;         // 소속 기관 ID
    private String deptNm;           // 부서명
    private String emailAddr;        // 이메일
    private boolean accountLock;     // 계정 잠금 여부
    private int loginFailCnt;        // 로그인 실패 횟수 (5회 초과 시 잠금)
    private String lastLoginDt;      // 마지막 로그인 일시

    private Collection<? extends GrantedAuthority> authorities;

    /* ── UserDetails 인터페이스 구현 ─────────────────────── */

    @Override
    public String getUsername() {
        return this.userId;
    }

    @Override
    public String getPassword() {
        return this.password;
    }

    @Override
    public Collection<? extends GrantedAuthority> getAuthorities() {
        return this.authorities;
    }

    /** 계정 만료 여부 (true = 유효) */
    @Override
    public boolean isAccountNonExpired() {
        return true;
    }

    /** 계정 잠금 여부 (true = 잠금 아님) */
    @Override
    public boolean isAccountNonLocked() {
        return !this.accountLock;
    }

    /** 비밀번호 만료 여부 (true = 유효) */
    @Override
    public boolean isCredentialsNonExpired() {
        return true;
    }

    /** 계정 활성 여부 */
    @Override
    public boolean isEnabled() {
        return !this.accountLock;
    }
}
