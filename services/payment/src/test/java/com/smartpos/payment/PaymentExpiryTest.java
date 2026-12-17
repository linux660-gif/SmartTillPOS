package com.smartpos.payment;

import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.ReferenceType;
import com.smartpos.payment.dto.CreatePaymentRequest;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.security.Actor;
import com.smartpos.payment.service.PaymentService;
import com.smartpos.payment.support.ProviderStubs;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.client.ExpectedCount;

import java.math.BigDecimal;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

/** Own context and database: the timeout is 1 ms here, so pending payments expire straight away. */
@SpringBootTest(properties = {
        "payment.pending-timeout=1ms",
        "spring.datasource.url=jdbc:h2:mem:expiry-test;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1"
})
@ActiveProfiles("test")
@Import(ProviderStubs.class)
class PaymentExpiryTest {

    @Autowired
    private PaymentService payments;

    @Autowired
    private ProviderStubs.MockProviders providers;

    @Test
    void pendingPayPalPaymentIsCancelledAfterTheTimeout() throws Exception {
        String orderId = "ORDER-" + UUID.randomUUID();
        providers.server().expect(ExpectedCount.max(1), requestTo("http://paypal.test/v1/oauth2/token"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("{\"access_token\":\"t\",\"expires_in\":32400}", MediaType.APPLICATION_JSON));
        providers.server().expect(requestTo("http://paypal.test/v2/checkout/orders"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("{\"id\":\"" + orderId + "\",\"links\":[{\"href\":\"https://paypal.test/a\",\"rel\":\"payer-action\"}]}",
                        MediaType.APPLICATION_JSON));

        var request = new CreatePaymentRequest(null, ReferenceType.SALE, UUID.randomUUID(), "USD", new BigDecimal("10.00"),
                List.of(new SplitRequest(PaymentMethod.PAYPAL, new BigDecimal("10.00"), null, null, null)));
        var created = payments.create(request, new Actor("emp-1", "CASHIER", "till-1"), null, null);
        assertThat(created.status()).isEqualTo(PaymentStatus.PENDING);

        Thread.sleep(20);
        int expired = payments.expireStalePayments();

        assertThat(expired).isGreaterThanOrEqualTo(1);
        assertThat(payments.get(created.payment().id()).status()).isEqualTo(PaymentStatus.CANCELLED);
    }
}
