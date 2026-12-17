package com.smartpos.payment.service;

import com.smartpos.payment.config.PaymentProperties;
import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.RefundStatus;
import com.smartpos.payment.dto.MpesaCallbackEnvelope;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.exception.ApiException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;

import java.math.BigDecimal;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Safaricom Daraja: OAuth token, STK push (Lipa na M-Pesa Online) and the STK callback.
 * The customer confirms on their phone, so the split stays PENDING until the callback arrives.
 */
@Service
public class MpesaService implements PaymentProcessor {

    private static final Logger log = LoggerFactory.getLogger(MpesaService.class);
    private static final ZoneId NAIROBI = ZoneId.of("Africa/Nairobi");
    private static final DateTimeFormatter TIMESTAMP = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");
    /** Kenyan mobile numbers in international format: 2547XXXXXXXX or 2541XXXXXXXX. */
    private static final Pattern MSISDN = Pattern.compile("^254[17]\\d{8}$");
    private static final String CURRENCY = "KES";

    private final PaymentProperties.Mpesa props;
    private final RestClient rest;
    private final Clock clock;
    private volatile CachedToken token;

    public MpesaService(PaymentProperties properties, RestClient.Builder restClientBuilder, Clock clock) {
        this.props = properties.getMpesa();
        this.clock = clock;
        this.rest = restClientBuilder.clone().baseUrl(props.getBaseUrl()).build();
    }

    @Override
    public PaymentMethod method() {
        return PaymentMethod.MPESA;
    }

    @Override
    public void validate(SplitRequest request, PaymentDirection direction, String currency) {
        if (!props.isEnabled()) {
            throw ApiException.unprocessable("PROVIDER_DISABLED", "M-Pesa is not enabled on this server");
        }
        if (direction == PaymentDirection.OUT) {
            throw ApiException.unprocessable("METHOD_NOT_FOR_DIRECTION", "M-Pesa payouts are not supported; record supplier payouts as CASH");
        }
        if (!CURRENCY.equals(currency)) {
            throw ApiException.unprocessable("CURRENCY_NOT_SUPPORTED", "M-Pesa only settles in KES");
        }
        if (request.customerPhone() == null || !MSISDN.matcher(request.customerPhone()).matches()) {
            throw ApiException.unprocessable("INVALID_PHONE", "customerPhone must be 254 followed by 9 digits, for example 254712345678");
        }
        if (request.amount().stripTrailingZeros().scale() > 0) {
            throw ApiException.unprocessable("MPESA_WHOLE_SHILLINGS", "M-Pesa STK push takes whole shillings only");
        }
    }

    @Override
    public void prepare(PaymentSplit split, SplitRequest request) {
        split.setCustomerPhone(request.customerPhone());
    }

    @Override
    public ProcessingResult initiate(PaymentSplit split, Payment payment, String paymentToken) {
        try {
            String timestamp = Instant.now(clock).atZone(NAIROBI).format(TIMESTAMP);
            String password = Base64.getEncoder().encodeToString(
                    (props.getShortcode() + props.getPasskey() + timestamp).getBytes(StandardCharsets.UTF_8));

            Map<String, Object> body = new LinkedHashMap<>();
            body.put("BusinessShortCode", props.getShortcode());
            body.put("Password", password);
            body.put("Timestamp", timestamp);
            body.put("TransactionType", props.getTransactionType());
            body.put("Amount", BigInteger.valueOf(split.getAmount().longValueExact()));
            body.put("PartyA", split.getCustomerPhone());
            body.put("PartyB", props.getShortcode());
            body.put("PhoneNumber", split.getCustomerPhone());
            body.put("CallBackURL", callbackUrl());
            body.put("AccountReference", "POS" + payment.getId().toString().substring(0, 8).toUpperCase());
            body.put("TransactionDesc", "SmartTill POS");

            JsonNode response = rest.post()
                    .uri("/mpesa/stkpush/v1/processrequest")
                    .headers(headers -> headers.setBearerAuth(accessToken()))
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .body(JsonNode.class);

            if (response == null || !"0".equals(response.path("ResponseCode").asText())) {
                String description = response == null ? "no response" : response.path("ResponseDescription").asText();
                return ProcessingResult.failed("M-Pesa rejected the request: " + description);
            }
            return ProcessingResult.pending(response.path("CheckoutRequestID").asText(), null);
        } catch (RestClientException | ProviderException ex) {
            log.warn("M-Pesa STK push failed for split {}: {}", split.getId(), ex.getMessage());
            return ProcessingResult.failed("M-Pesa unavailable: " + ex.getMessage());
        }
    }

    /** M-Pesa reversals need a Daraja security credential that this service does not hold, so a person does them. */
    @Override
    public RefundOutcome refund(PaymentSplit split, BigDecimal amount) {
        log.warn("M-Pesa refund of {} on split {} must be reversed manually on the Daraja portal", amount, split.getId());
        return new RefundOutcome(RefundStatus.MANUAL_REQUIRED, null);
    }

    /**
     * Turns a Daraja callback into a settlement. The token check happens in MpesaController.
     * A missing ResultCode or CheckoutRequestID means the body is not a callback we can use.
     */
    public CallbackResult parseCallback(MpesaCallbackEnvelope envelope) {
        if (envelope == null || envelope.body() == null || envelope.body().stkCallback() == null) {
            throw ApiException.badRequest("MALFORMED_CALLBACK", "Missing Body.stkCallback");
        }
        MpesaCallbackEnvelope.StkCallback cb = envelope.body().stkCallback();
        if (cb.checkoutRequestId() == null) {
            throw ApiException.badRequest("MALFORMED_CALLBACK", "Missing CheckoutRequestID");
        }
        String receipt = null;
        BigDecimal amount = null;
        if (cb.callbackMetadata() != null && cb.callbackMetadata().items() != null) {
            for (MpesaCallbackEnvelope.Item item : cb.callbackMetadata().items()) {
                if (item.name() == null || item.value() == null) {
                    continue;
                }
                switch (item.name()) {
                    case "MpesaReceiptNumber" -> receipt = String.valueOf(item.value());
                    case "Amount" -> amount = new BigDecimal(String.valueOf(item.value()));
                    default -> {
                        // other metadata is not needed for settlement
                    }
                }
            }
        }
        return new CallbackResult(cb.checkoutRequestId(), cb.resultCode() == 0, cb.resultCode(), cb.resultDesc(), receipt, amount);
    }

    /** What a callback means for one split. Success is ResultCode 0; anything else is a decline or cancel. */
    public record CallbackResult(String checkoutRequestId, boolean success, int resultCode,
                                 String resultDesc, String receipt, BigDecimal amount) {
    }

    private String callbackUrl() {
        return props.getCallbackUrl() + "/" + props.getCallbackToken();
    }

    private String accessToken() {
        CachedToken cached = token;
        if (cached != null && Instant.now(clock).isBefore(cached.expiresAt())) {
            return cached.value();
        }
        String basic = Base64.getEncoder().encodeToString(
                (props.getConsumerKey() + ":" + props.getConsumerSecret()).getBytes(StandardCharsets.UTF_8));
        JsonNode response = rest.get()
                .uri("/oauth/v1/generate?grant_type=client_credentials")
                .header(HttpHeaders.AUTHORIZATION, "Basic " + basic)
                .accept(MediaType.APPLICATION_JSON)
                .retrieve()
                .body(JsonNode.class);
        String value = response == null ? "" : response.path("access_token").asText();
        if (value.isBlank()) {
            throw new ProviderException("M-Pesa token response had no access_token");
        }
        long expiresIn = response.path("expires_in").asLong(3599L);
        token = new CachedToken(value, Instant.now(clock).plusSeconds(Math.max(expiresIn - 60, 60)));
        return value;
    }

    private record CachedToken(String value, Instant expiresAt) {
    }
}
