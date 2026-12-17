package com.smartpos.payment.service;

import com.smartpos.payment.config.PaymentProperties;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.dto.MpesaCallbackEnvelope;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.exception.ApiException;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;

import java.math.BigDecimal;
import java.time.Clock;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class MpesaServiceTest {

    private final PaymentProperties properties = enabledProperties();
    private final MpesaService mpesa = new MpesaService(properties, RestClient.builder(), Clock.systemUTC());

    @Test
    void parsesSuccessfulCallbackWithReceiptAndAmount() {
        var envelope = new MpesaCallbackEnvelope(new MpesaCallbackEnvelope.Body(new MpesaCallbackEnvelope.StkCallback(
                "m-1", "ws_CO_1", 0, "The service request is processed successfully.",
                new MpesaCallbackEnvelope.CallbackMetadata(List.of(
                        new MpesaCallbackEnvelope.Item("Amount", 200),
                        new MpesaCallbackEnvelope.Item("MpesaReceiptNumber", "NLJ7RT61SV"),
                        new MpesaCallbackEnvelope.Item("PhoneNumber", 254712345678L))))));

        MpesaService.CallbackResult result = mpesa.parseCallback(envelope);

        assertThat(result.success()).isTrue();
        assertThat(result.checkoutRequestId()).isEqualTo("ws_CO_1");
        assertThat(result.receipt()).isEqualTo("NLJ7RT61SV");
        assertThat(result.amount()).isEqualByComparingTo(new BigDecimal("200"));
    }

    @Test
    void cancelledByCustomerIsAFailure() {
        var envelope = new MpesaCallbackEnvelope(new MpesaCallbackEnvelope.Body(new MpesaCallbackEnvelope.StkCallback(
                "m-2", "ws_CO_2", 1032, "Request cancelled by user", null)));

        MpesaService.CallbackResult result = mpesa.parseCallback(envelope);

        assertThat(result.success()).isFalse();
        assertThat(result.receipt()).isNull();
    }

    @Test
    void rejectsBodiesThatAreNotCallbacks() {
        assertThatThrownBy(() -> mpesa.parseCallback(new MpesaCallbackEnvelope(null)))
                .isInstanceOf(ApiException.class)
                .hasMessageContaining("stkCallback");
    }

    @Test
    void validatesPhoneFormat() {
        SplitRequest badPhone = new SplitRequest(PaymentMethod.MPESA, new BigDecimal("100"), null, "0712345678", null);

        assertThatThrownBy(() -> mpesa.validate(badPhone, PaymentDirection.IN, "KES"))
                .isInstanceOf(ApiException.class)
                .hasMessageContaining("254");
    }

    @Test
    void validatesWholeShillings() {
        SplitRequest cents = new SplitRequest(PaymentMethod.MPESA, new BigDecimal("100.50"), null, "254712345678", null);

        assertThatThrownBy(() -> mpesa.validate(cents, PaymentDirection.IN, "KES"))
                .isInstanceOf(ApiException.class)
                .hasMessageContaining("whole shillings");
    }

    private static PaymentProperties enabledProperties() {
        PaymentProperties props = new PaymentProperties();
        props.getMpesa().setEnabled(true);
        return props;
    }
}
