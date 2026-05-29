package com.template.gateway.filter;

import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import javax.servlet.*;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;

@Slf4j
@Configuration
public class XssFilterConfig {

    @Bean
    public FilterRegistrationBean<SqlInjectionFilter> sqlInjectionFilter() {
        FilterRegistrationBean<SqlInjectionFilter> bean = new FilterRegistrationBean<>();
        bean.setFilter(new SqlInjectionFilter());
        bean.setOrder(2);
        bean.addUrlPatterns("/*");
        return bean;
    }

    public static class SqlInjectionFilter implements Filter {

        private static final String[] DANGEROUS_PATTERNS = {
            "--", "/*", "*/",
            "DROP ", "DELETE FROM", "TRUNCATE ",
            "UNION SELECT", "EXEC(", "EXECUTE(",
            "XP_", "SP_", "0x",
            "<SCRIPT", "JAVASCRIPT:", "VBSCRIPT:"
        };

        @Override
        public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
                throws IOException, ServletException {

            HttpServletRequest  req  = (HttpServletRequest)  request;
            HttpServletResponse resp = (HttpServletResponse) response;

            String queryString = req.getQueryString();
            if (queryString != null) {
                String upper = queryString.toUpperCase();
                for (String pattern : DANGEROUS_PATTERNS) {
                    if (upper.contains(pattern.toUpperCase())) {
                        log.warn("[Security] SQL injection blocked - uri={}, pattern={}, ip={}",
                            req.getRequestURI(), pattern, req.getRemoteAddr());
                        resp.setStatus(HttpServletResponse.SC_BAD_REQUEST);
                        resp.setContentType("application/json;charset=UTF-8");
                        resp.getWriter().write(
                            "{\"result\":\"fail\",\"message\":\"Request not allowed.\"}"
                        );
                        return;
                    }
                }
            }
            chain.doFilter(request, response);
        }

        @Override public void init(FilterConfig filterConfig) {}
        @Override public void destroy() {}
    }
}
