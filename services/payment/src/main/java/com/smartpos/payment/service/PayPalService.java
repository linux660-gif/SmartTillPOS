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
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Map;

/**
 * PayPal Orders v2. The till creates an order and shows the buyer the approval link; after the buyer approves,
 * the UI calls the capture endpoint, which captures the order and stores the capture id for later refunds.
 */
@Service
public class PayPalService implements PaymentProcessor {

    private final PaymentProperties.PayPal props;
    private final RestClient rest;
    private final Clock clock;
    private volatile CachedToken token;

    public PayPalService(PaymentProperties properties, RestClient.Builder restClientBuilder, Clock clock) {
        this.props = properties.getPaypal();
        this.clock = clock;
        this.rest = restClientBuilder.clone().baseUrl(props.getBaseUrl()).build();
    }

    @Override
    public PaymentMethod method() {
        return PaymentMethod.PAYPAL;
    }

    @Override
    public void validate(SplitRequest request, PaymentDirection direction, String currency) {
        if (!props.isEnabled()) {
            throw ApiException.unprocessable("PROVIDER_DISABLED", "PayPal is not enabled on this server");
        }
        if (direction == PaymentDirection.OUT) {
            throw ApiException.unprocessable("METHOD_NOT_FOR_DIRECTION", "PayPal payouts are not supported; record supplier payouts as CASH");
        }
    }

    @Override
    public ProcessingResult initiate(PaymentSplit split, Payment payment, String paymentToken) {
        Map<String, Object> body = Map.of(
                "intent", "CAPTURE",
                "purchase_units", List.of(Map.of(
                        "reference_id", split.getId().toString(),
                        "custom_id", payment.getId().toString(),
                        "amount", Map.of(
                                "currency_code", payment.getCurrency(),
                                "value", formatAmount(split.getAmount())))),
                "application_context", Map.of(
                        "return_url", props.getReturnUrl(),
                        "cancel_url", props.getCancelUrl(),
                        "user_action", "PAY_NOW",
                        "shipping_preference", "NO_SHIPPING"));
        try {
            JsonNode order = rest.post()
                    .uri("/v2/checkout/orders")
                    .headers(headers -> {
                        headers.setBearerAuth(accessToken());
                        headers.set("PayPal-Request-Id", split.getId().toString());
                    })
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .body(JsonNode.class);
            String orderId = order == null ? "" : order.path("id").asText();
            String approveUrl = approvalLink(order);
            if (orderId.isBlank() || approveUrl == null) {
                return ProcessingResult.failed("PayPal did not return an order with an approval link");
            }
            return ProcessingResult.pending(orderId, approveUrl);
        } catch (RestClientException | ProviderException ex) {
            return ProcessingResult.failed("PayPal unavailable: " + ex.getMessage());
        }
    }

    /** Captures an order the buyer has approved. Returns CAPTURED with the capture id, or FAILED. */
    public ProcessingResult capture(String orderId) {
        try {
            JsonNode capture = rest.post()
                    .uri("/v2/checkout/orders/{id}/capture", orderId)
                    .headers(headers -> {
                        headers.setBearerAuth(accessToken());
                        headers.set("PayPal-Request-Id", "capture-" + orderId);
                    })
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of())
                    .retrieve()
                    .body(JsonNode.class);
            String status = capture == null ? "" : capture.path("status").asText();
            if (!"COMPLETED".equals(status)) {
                return ProcessingResult.failed("PayPal order status is '" + status + "'");
            }
            String captureId = capture.path("purchase_units").path(0).path("payments")
                    .path("captures").path(0).path("id").asText();
            if (captureId.isBlank()) {
                return ProcessingResult.failed("PayPal capture id missing from response");
            }
            return ProcessingResult.captured(orderId, captureId);
        } catch (RestClientException | ProviderException ex) {
            return ProcessingResult.failed("PayPal capture failed: " + ex.getMessage());
        }
    }

    @Override
    public RefundOutcome refund(PaymentSplit split, BigDecimal amount) {
        String currency = split.getPayment().getCurrency();
        Map<String, Object> body = Map.of("amount", Map.of(
                "currency_code", currency,
                "value", formatAmount(amount)));
        JsonNode refund = rest.post()
                .uri("/v2/payments/captures/{id}/refund", split.getProviderCaptureReference())
                .headers(headers -> {
                    headers.setBearerAuth(accessToken());
                    headers.set("PayPal-Request-Id", "refund-" + split.getId() + "-" + split.getRefundedAmount().toPlainString());
                })
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .retrieve()
                .body(JsonNode.class);
        String status = refund == null ? "" : refund.path("status").asText();
        if (!"COMPLETED".equals(status)) {
            throw new ProviderException("PayPal refund status is '" + status + "'");
        }
        return new RefundOutcome(RefundStatus.COMPLETED, refund.path("id").asText());
    }

    private static String approvalLink(JsonNode order) {
        if (order == null) {
            return null;
        }
        for (JsonNode link : order.path("links")) {
            String rel = link.path("rel").asText();
            if ("payer-action".equals(rel) || "approve".equals(rel)) {
                return link.path("href").asText();
            }
        }
        return null;
    }

    private static String formatAmount(BigDecimal amount) {
        return amount.setScale(2, RoundingMode.HALF_UP).toPlainString();
    }

    private String accessToken() {
        CachedToken cached = token;
        if (cached != null && Instant.now(clock).isBefore(cached.expiresAt())) {
            return cached.value();
        }
        String basic = Base64.getEncoder().encodeToString(
                (props.getClientId() + ":" + props.getClientSecret()).getBytes(StandardCharsets.UTF_8));
        JsonNode response = rest.post()
                .uri("/v1/oauth2/token")
                .header(HttpHeaders.AUTHORIZATION, "Basic " + basic)
                .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                .body("grant_type=client_credentials")
                .retrieve()
                .body(JsonNode.class);
        String value = response == null ? "" : response.path("access_token").asText();
        if (value.isBlank()) {
            throw new ProviderException("PayPal token response had no access_token");
        }
        long expiresIn = response.path("expires_in").asLong(32_400L);
        token = new CachedToken(value, Instant.now(clock).plusSeconds(Math.max(expiresIn - 60, 60)));
        return value;
    }

    private record CachedToken(String value, Instant expiresAt) {
    }
}
