package com.smartpos.payment.service;

import com.smartpos.payment.config.PaymentProperties;
import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.RefundStatus;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.exception.ApiException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Locale;

/**
 * Card payments through Stripe. The till collects the card with Stripe's terminal or Elements SDK and sends
 * only the PaymentMethod id ({@code pm_...}); raw card numbers never reach this service.
 */
@Service
public class StripeService implements PaymentProcessor {

    private static final String PAYMENT_METHOD_PREFIX = "pm_";

    private final PaymentProperties.Stripe props;
    private final RestClient rest;
    private final ObjectMapper objectMapper;

    public StripeService(PaymentProperties properties, RestClient.Builder restClientBuilder, ObjectMapper objectMapper) {
        this.props = properties.getStripe();
        this.objectMapper = objectMapper;
        this.rest = restClientBuilder.clone()
                .baseUrl(props.getBaseUrl())
                .defaultHeader(HttpHeaders.AUTHORIZATION, "Bearer " + props.getSecretKey())
                .build();
    }

    @Override
    public PaymentMethod method() {
        return PaymentMethod.CARD;
    }

    @Override
    public void validate(SplitRequest request, PaymentDirection direction, String currency) {
        if (!props.isEnabled()) {
            throw ApiException.unprocessable("PROVIDER_DISABLED", "Card payments are not enabled on this server");
        }
        if (direction == PaymentDirection.OUT) {
            throw ApiException.unprocessable("METHOD_NOT_FOR_DIRECTION", "Card payouts are not supported; record supplier payouts as CASH");
        }
        if (request.paymentToken() == null || !request.paymentToken().startsWith(PAYMENT_METHOD_PREFIX)) {
            throw ApiException.unprocessable("CARD_TOKEN_REQUIRED", "Card payments need a Stripe PaymentMethod token (pm_...) from the till");
        }
    }

    /**
     * Creates and confirms a PaymentIntent in one call. The Idempotency-Key is the split id,
     * so a retried request cannot charge the card twice.
     */
    @Override
    public ProcessingResult initiate(PaymentSplit split, Payment payment, String paymentToken) {
        MultiValueMap<String, String> form = new LinkedMultiValueMap<>();
        form.add("amount", toMinorUnits(split.getAmount()));
        form.add("currency", payment.getCurrency().toLowerCase(Locale.ROOT));
        form.add("payment_method", paymentToken);
        form.add("payment_method_types[]", "card");
        form.add("confirm", "true");
        form.add("metadata[payment_id]", payment.getId().toString());
        form.add("metadata[split_id]", split.getId().toString());
        try {
            JsonNode intent = rest.post()
                    .uri("/v1/payment_intents")
                    .header("Idempotency-Key", split.getId().toString())
                    .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                    .body(form)
                    .retrieve()
                    .body(JsonNode.class);
            String intentId = intent == null ? "" : intent.path("id").asText();
            String status = intent == null ? "" : intent.path("status").asText();
            if ("succeeded".equals(status) && !intentId.isBlank()) {
                return ProcessingResult.captured(intentId, null);
            }
            // requires_action (3-D Secure) cannot be completed at a till without a redirect, so it is declined.
            return ProcessingResult.failed("Card payment not completed (status " + status + ")");
        } catch (RestClientResponseException ex) {
            String prefix = ex.getStatusCode().value() == 402 ? "Card declined" : "Stripe error";
            return ProcessingResult.failed(prefix + ": " + stripeMessage(ex));
        } catch (RestClientException ex) {
            return ProcessingResult.failed("Stripe unavailable: " + ex.getMessage());
        }
    }

    @Override
    public RefundOutcome refund(PaymentSplit split, BigDecimal amount) {
        MultiValueMap<String, String> form = new LinkedMultiValueMap<>();
        form.add("payment_intent", split.getProviderReference());
        form.add("amount", toMinorUnits(amount));
        JsonNode refund = rest.post()
                .uri("/v1/refunds")
                .header("Idempotency-Key", "refund-" + split.getId() + "-" + split.getRefundedAmount().toPlainString())
                .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                .body(form)
                .retrieve()
                .body(JsonNode.class);
        String status = refund == null ? "" : refund.path("status").asText();
        if (!"succeeded".equals(status)) {
            throw new ProviderException("Stripe refund status is '" + status + "'");
        }
        return new RefundOutcome(RefundStatus.COMPLETED, refund.path("id").asText());
    }

    private String stripeMessage(RestClientResponseException ex) {
        try {
            JsonNode error = objectMapper.readTree(ex.getResponseBodyAsString()).path("error");
            String message = error.path("message").asText();
            return message.isBlank() ? "request failed" : message;
        } catch (RuntimeException parseError) {
            return "request failed";
        }
    }

    /** Stripe takes amounts in the smallest currency unit (cents for KES and USD). */
    static String toMinorUnits(BigDecimal amount) {
        return amount.movePointRight(2).setScale(0, RoundingMode.HALF_UP).toPlainString();
    }
}
