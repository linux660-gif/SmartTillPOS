package com.smartpos.payment.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** Service-level OpenAPI document. The API gateway merges it into the single Swagger UI at /docs. */
@Configuration
public class SwaggerConfig {

    @Bean
    public OpenAPI paymentOpenApi() {
        return new OpenAPI().info(new Info()
                .title("Smart Till - Payment Service")
                .version("0.1.0")
                .description("Cash, M-Pesa, card and PayPal payments, split tender, refunds, supplier payouts and reconciliation."));
    }
}
