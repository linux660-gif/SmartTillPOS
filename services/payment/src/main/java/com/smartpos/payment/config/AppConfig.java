package com.smartpos.payment.config;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.restclient.RestClientCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.scheduling.annotation.EnableScheduling;

import java.time.Clock;
import java.time.Duration;

/** Shared infrastructure: injectable clock, scheduling for the expiry and outbox jobs, and provider HTTP timeouts. */
@Configuration
@EnableScheduling
@EnableConfigurationProperties(PaymentProperties.class)
public class AppConfig {

    @Bean
    public Clock clock() {
        return Clock.systemUTC();
    }

    /** README GW-6 / payment: a card or M-Pesa call that hangs must not hold a till forever. */
    @Bean
    public RestClientCustomizer providerTimeouts() {
        return builder -> {
            SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
            factory.setConnectTimeout(Duration.ofSeconds(5));
            factory.setReadTimeout(Duration.ofSeconds(30));
            builder.requestFactory(factory);
        };
    }
}
