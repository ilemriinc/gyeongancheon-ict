package com.template.gateway.config;

import com.zaxxer.hikari.HikariDataSource;
import org.springframework.boot.autoconfigure.jdbc.DataSourceProperties;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;

import javax.sql.DataSource;

/**
 * DataSource 설정
 * - Spring Boot auto-configure 사용
 * - application.yml의 spring.datasource 값 자동 바인딩
 */
@Configuration
public class DataSourceConfig {

    /**
     * JdbcTemplate Bean
     * - Spring Boot가 DataSource를 auto-configure하면 자동 생성되지만
     *   명시적으로 선언하여 의존성 주입 명확화
     */
    @Bean
    public JdbcTemplate jdbcTemplate(DataSource dataSource) {
        return new JdbcTemplate(dataSource);
    }
}
