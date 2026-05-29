package com.template.gateway.security;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.stereotype.Service;

import java.util.List;

@Slf4j
@Service
@RequiredArgsConstructor
public class EgovUserDetailsService implements UserDetailsService {

    private final JdbcTemplate jdbcTemplate;

    private static final String SELECT_USER_SQL =
            "SELECT user_id, user_nm, password, user_role, " +
            "       orgnzt_id, dept_nm, email_addr, " +
            "       account_lock, login_fail_cnt, " +
            "       to_char(last_login_dt, 'YYYY-MM-DD HH24:MI:SS') AS last_login_dt " +
            "FROM tb_user WHERE user_id = ?";

    @Override
    public UserDetails loadUserByUsername(String userId) throws UsernameNotFoundException {

        log.debug("[Auth] Loading user: {}", userId);

        if (userId == null || userId.isBlank()) {
            throw new UsernameNotFoundException("Username is required.");
        }

        EgovUserVO userVO;
        try {
            userVO = jdbcTemplate.queryForObject(SELECT_USER_SQL, (rs, rowNum) -> {
                EgovUserVO vo = new EgovUserVO();
                vo.setUserId(rs.getString("user_id"));
                vo.setUserNm(rs.getString("user_nm"));
                vo.setPassword(rs.getString("password"));
                vo.setUserRole(rs.getString("user_role"));
                vo.setOrgnztId(rs.getString("orgnzt_id"));
                vo.setDeptNm(rs.getString("dept_nm"));
                vo.setEmailAddr(rs.getString("email_addr"));
                vo.setAccountLock(rs.getBoolean("account_lock"));
                vo.setLoginFailCnt(rs.getInt("login_fail_cnt"));
                vo.setLastLoginDt(rs.getString("last_login_dt"));
                vo.setAuthorities(List.of(new SimpleGrantedAuthority(rs.getString("user_role"))));
                return vo;
            }, userId);

        } catch (EmptyResultDataAccessException e) {
            log.warn("[Auth] User not found: {}", userId);
            throw new UsernameNotFoundException("Invalid username or password.");

        } catch (Exception e) {
            log.error("[Auth] DB error while loading user: {}", e.getMessage(), e);
            throw new UsernameNotFoundException("Authentication error.");
        }

        if (userVO.getLoginFailCnt() >= 5) {
            userVO.setAccountLock(true);
            log.warn("[Auth] Account locked - fail count={}: {}", userVO.getLoginFailCnt(), userId);
        }

        log.debug("[Auth] User loaded: {}, role={}", userId, userVO.getUserRole());
        return userVO;
    }
}
