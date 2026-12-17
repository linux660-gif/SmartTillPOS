package com.smartpos.payment.support;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

/**
 * Routes every provider call (M-Pesa, Stripe, PayPal) into one MockRestServiceServer.
 * The builder is bound when the bean is created, before any processor clones it, so all providers are mocked.
 */
@TestConfiguration(proxyBeanMethods = false)
public class ProviderStubs {

    @Bean
    public MockProviders mockProviders() {
        return new MockProviders();
    }

    @Bean
    @Primary
    public RestClient.Builder restClientBuilder(MockProviders providers) {
        RestClient.Builder builder = RestClient.builder();
        providers.bind(builder);
        return builder;
    }

    public static class MockProviders {

        private MockRestServiceServer server;

        void bind(RestClient.Builder builder) {
            this.server = MockRestServiceServer.bindTo(builder).ignoreExpectOrder(true).build();
        }

        public MockRestServiceServer server() {
            return server;
        }
    }
}
