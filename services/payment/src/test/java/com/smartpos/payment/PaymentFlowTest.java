package com.smartpos.payment;

import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.ReferenceType;
import com.smartpos.payment.dto.CreatePaymentRequest;
import com.smartpos.payment.dto.RefundRequest;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.repository.OutboxEventRepository;
import com.smartpos.payment.support.ProviderStubs;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.client.ExpectedCount;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.test.web.servlet.ResultActions;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;

import static org.hamcrest.Matchers.containsString;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import static org.assertj.core.api.Assertions.assertThat;

/**
 * End-to-end over HTTP with H2 and mocked provider endpoints (M-Pesa, Stripe, PayPal).
 * Covers cash, split tender, declines, the M-Pesa callback, PayPal capture, refunds, payouts and reconciliation.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(ProviderStubs.class)
class PaymentFlowTest {

    private static final String CASHIER = "CASHIER";
    private static final String MANAGER = "MANAGER";
    private static final String CALLBACK_PATH = "/payments/mpesa/callback/test-callback-token";
    private static final String PHONE = "254712345678";

    @Autowired
    private MockMvc mvc;

    @Autowired
    private ObjectMapper json;

    @Autowired
    private ProviderStubs.MockProviders providers;

    @Autowired
    private OutboxEventRepository outbox;

    @BeforeEach
    void resetProviders() {
        providers.server().reset();
    }

    @Test
    void cashSaleCapturesImmediatelyWithChangeAndWritesOutboxEvent() throws Exception {
        UUID sale = UUID.randomUUID();
        var body = request(ReferenceType.SALE, sale, "500.00",
                split(PaymentMethod.CASH, "500.00", "1000.00", null, null));

        MvcResult result = send(post("/payments"), CASHIER, "cash-" + UUID.randomUUID(), body)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[0].status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[0].changeAmount").value(500.0))
                .andReturn();

        String paymentId = idOf(result);
        assertThat(outbox.findAll())
                .anyMatch(event -> event.getAggregateId().toString().equals(paymentId)
                        && event.getEventType().equals("payment.captured"));
    }

    @Test
    void idempotencyKeyReplaysTheSamePaymentAndRejectsADifferentBody() throws Exception {
        String key = "replay-" + UUID.randomUUID();
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "120.00",
                split(PaymentMethod.CASH, "120.00", "120.00", null, null));

        MvcResult first = send(post("/payments"), CASHIER, key, body).andExpect(status().isCreated()).andReturn();
        MvcResult replay = send(post("/payments"), CASHIER, key, body)
                .andExpect(status().isOk())
                .andExpect(header().string("Idempotent-Replayed", "true"))
                .andReturn();
        assertThat(idOf(replay)).isEqualTo(idOf(first));

        var different = request(ReferenceType.SALE, UUID.randomUUID(), "999.00",
                split(PaymentMethod.CASH, "999.00", "999.00", null, null));
        send(post("/payments"), CASHIER, key, different)
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code").value("IDEMPOTENCY_KEY_REUSED"));
    }

    @Test
    void cardDeclineReturns402AndTheStoredPaymentIsFailed() throws Exception {
        stubStripeDecline();
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "250.00",
                split(PaymentMethod.CARD, "250.00", null, null, "pm_card_visa"));

        send(post("/payments"), CASHIER, "decline-" + UUID.randomUUID(), body)
                .andExpect(status().isPaymentRequired())
                .andExpect(jsonPath("$.error.code").value("PAYMENT_DECLINED"))
                .andExpect(jsonPath("$.error.message").value(containsString("declined")))
                .andExpect(jsonPath("$.error.details.status").value("FAILED"))
                .andExpect(jsonPath("$.error.details.splits[0].status").value("FAILED"));
    }

    @Test
    void splitTenderCashAndCardThenPartialCardRefundByManager() throws Exception {
        String intentId = "pi_" + UUID.randomUUID();
        stubStripeCharge(intentId);
        stubStripeRefund();
        UUID sale = UUID.randomUUID();
        var body = request(ReferenceType.SALE, sale, "500.00",
                split(PaymentMethod.CASH, "100.00", "100.00", null, null),
                split(PaymentMethod.CARD, "400.00", null, null, "pm_card_visa"));

        MvcResult created = send(post("/payments"), CASHIER, "split-" + UUID.randomUUID(), body)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[1].providerReference").value(intentId))
                .andReturn();
        String paymentId = idOf(created);
        String cardSplitId = field(created, "splits", 1, "id");

        var refund = new RefundRequest(UUID.fromString(cardSplitId), new BigDecimal("150.00"), "Customer returned one item");

        send(post("/payments/" + paymentId + "/refunds"), CASHIER, null, refund)
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        send(post("/payments/" + paymentId + "/refunds"), MANAGER, null, refund)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("COMPLETED"))
                .andExpect(jsonPath("$.amount").value(150.0));

        mvc.perform(get("/payments/" + paymentId).header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("PARTIALLY_REFUNDED"))
                .andExpect(jsonPath("$.refundedAmount").value(150.0));
    }

    @Test
    void mpesaStkPushStaysPendingUntilTheCallbackCapturesIt() throws Exception {
        String checkoutId = "ws_CO_" + UUID.randomUUID();
        stubMpesaToken();
        stubStkPush(checkoutId, "0");
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "500.00",
                split(PaymentMethod.CASH, "300.00", "300.00", null, null),
                split(PaymentMethod.MPESA, "200.00", null, PHONE, null));

        MvcResult created = send(post("/payments"), CASHIER, "mpesa-" + UUID.randomUUID(), body)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("PENDING"))
                .andExpect(jsonPath("$.splits[0].status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[1].status").value("PENDING"))
                .andExpect(jsonPath("$.splits[1].providerReference").value(checkoutId))
                .andReturn();
        String paymentId = idOf(created);

        mvc.perform(post(CALLBACK_PATH.replace("test-callback-token", "wrong-token"))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(callbackJson(checkoutId, 0, 200, "NLJ7RT61SV")))
                .andExpect(status().isNotFound());

        mvc.perform(post(CALLBACK_PATH).contentType(MediaType.APPLICATION_JSON)
                        .content(callbackJson(checkoutId, 0, 200, "NLJ7RT61SV")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.ResultCode").value(0));

        // Safaricom retries: a second identical callback must not change anything.
        mvc.perform(post(CALLBACK_PATH).contentType(MediaType.APPLICATION_JSON)
                        .content(callbackJson(checkoutId, 0, 200, "NLJ7RT61SV")))
                .andExpect(status().isOk());

        mvc.perform(get("/payments/" + paymentId).header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(jsonPath("$.status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[1].status").value("CAPTURED"));
    }

    @Test
    void mpesaCancelledByCustomerReversesTheCapturedCash() throws Exception {
        String checkoutId = "ws_CO_" + UUID.randomUUID();
        stubMpesaToken();
        stubStkPush(checkoutId, "0");
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "500.00",
                split(PaymentMethod.CASH, "300.00", "300.00", null, null),
                split(PaymentMethod.MPESA, "200.00", null, PHONE, null));
        MvcResult created = send(post("/payments"), CASHIER, "mpesa-cancel-" + UUID.randomUUID(), body)
                .andExpect(status().isCreated())
                .andReturn();

        mvc.perform(post(CALLBACK_PATH).contentType(MediaType.APPLICATION_JSON)
                        .content(failedCallbackJson(checkoutId)))
                .andExpect(status().isOk());

        mvc.perform(get("/payments/" + idOf(created)).header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(jsonPath("$.status").value("FAILED"))
                .andExpect(jsonPath("$.failureReason").value(containsString("cancelled by user")))
                .andExpect(jsonPath("$.splits[0].status").value("REVERSED"))
                .andExpect(jsonPath("$.splits[1].status").value("FAILED"));
    }

    @Test
    void mpesaRejectedStkPushFailsThePaymentAndReversesCash() throws Exception {
        stubMpesaToken();
        stubStkPush("unused", "1");
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "500.00",
                split(PaymentMethod.CASH, "300.00", "300.00", null, null),
                split(PaymentMethod.MPESA, "200.00", null, PHONE, null));

        send(post("/payments"), CASHIER, "mpesa-reject-" + UUID.randomUUID(), body)
                .andExpect(status().isPaymentRequired())
                .andExpect(jsonPath("$.error.details.splits[0].status").value("REVERSED"))
                .andExpect(jsonPath("$.error.details.splits[1].status").value("FAILED"));
    }

    @Test
    void paypalApprovalThenCaptureCompletesThePayment() throws Exception {
        String orderId = "ORDER-" + UUID.randomUUID();
        stubPayPalToken();
        stubPayPalCreateOrder(orderId);
        stubPayPalCapture(orderId);
        var body = new CreatePaymentRequest(null, ReferenceType.SALE, UUID.randomUUID(), "USD", new BigDecimal("40.00"),
                List.of(split(PaymentMethod.PAYPAL, "40.00", null, null, null)));

        MvcResult created = send(post("/payments"), CASHIER, "paypal-" + UUID.randomUUID(), body)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("PENDING"))
                .andExpect(jsonPath("$.splits[0].redirectUrl").value("https://paypal.test/approve/" + orderId))
                .andReturn();

        mvc.perform(post("/payments/paypal/orders/" + orderId + "/capture")
                        .header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("CAPTURED"))
                .andExpect(jsonPath("$.splits[0].status").value("CAPTURED"));

        mvc.perform(get("/payments/" + idOf(created)).header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(jsonPath("$.status").value("CAPTURED"));
    }

    @Test
    void cardDeclineStopsBeforeAnMpesaPromptIsSent() throws Exception {
        stubStripeDecline();
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "500.00",
                split(PaymentMethod.MPESA, "200.00", null, PHONE, null),
                split(PaymentMethod.CARD, "300.00", null, null, "pm_card_visa"));

        // No M-Pesa expectations are set. If an STK push were sent, the mock server would fail the test.
        send(post("/payments"), CASHIER, "order-" + UUID.randomUUID(), body)
                .andExpect(status().isPaymentRequired())
                .andExpect(jsonPath("$.error.details.splits[1].status").value("FAILED"))
                .andExpect(jsonPath("$.error.details.splits[0].status").value("CANCELLED"));
    }

    @Test
    void supplierPayoutIsManagerOnlyAndCashOnly() throws Exception {
        var payout = new CreatePaymentRequest(com.smartpos.payment.domain.PaymentDirection.OUT,
                ReferenceType.SUPPLIER_INVOICE, UUID.randomUUID(), "KES", new BigDecimal("1000.00"),
                List.of(split(PaymentMethod.CASH, "1000.00", null, null, null)));

        send(post("/payments"), CASHIER, "payout-cashier-" + UUID.randomUUID(), payout)
                .andExpect(status().isForbidden());

        send(post("/payments"), MANAGER, "payout-" + UUID.randomUUID(), payout)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.direction").value("OUT"))
                .andExpect(jsonPath("$.status").value("CAPTURED"));

        var cardPayout = new CreatePaymentRequest(com.smartpos.payment.domain.PaymentDirection.OUT,
                ReferenceType.SUPPLIER_INVOICE, UUID.randomUUID(), "KES", new BigDecimal("50.00"),
                List.of(split(PaymentMethod.CARD, "50.00", null, null, "pm_card_visa")));
        send(post("/payments"), MANAGER, "payout-card-" + UUID.randomUUID(), cardPayout)
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.error.code").value("METHOD_NOT_FOR_DIRECTION"));
    }

    @Test
    void splitsMustAddUpToTheTotal() throws Exception {
        var body = request(ReferenceType.SALE, UUID.randomUUID(), "500.00",
                split(PaymentMethod.CASH, "300.00", "300.00", null, null));

        send(post("/payments"), CASHIER, "sum-" + UUID.randomUUID(), body)
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.error.code").value("SPLITS_DO_NOT_MATCH_TOTAL"));
    }

    @Test
    void invalidMpesaPhoneIsRejectedBeforeAnythingIsCaptured() throws Exception {
        UUID sale = UUID.randomUUID();
        var body = request(ReferenceType.SALE, sale, "300.00",
                split(PaymentMethod.CASH, "100.00", "100.00", null, null),
                split(PaymentMethod.MPESA, "200.00", null, "0712345678", null));

        send(post("/payments"), CASHIER, "phone-" + UUID.randomUUID(), body)
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.error.code").value("INVALID_PHONE"));

        mvc.perform(get("/payments").param("referenceType", "SALE").param("referenceId", sale.toString())
                        .header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isEmpty());
    }

    @Test
    void requestsWithoutGatewayIdentityAreUnauthorized() throws Exception {
        mvc.perform(get("/payments/" + UUID.randomUUID()).header("X-Request-Id", "trace-123"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("UNAUTHORIZED"))
                .andExpect(jsonPath("$.error.request_id").value("trace-123"));
    }

    @Test
    void reconciliationIsManagerOnlyAndSumsCapturedMoney() throws Exception {
        send(post("/payments"), CASHIER, "recon-" + UUID.randomUUID(),
                request(ReferenceType.SALE, UUID.randomUUID(), "75.00", split(PaymentMethod.CASH, "75.00", "75.00", null, null)))
                .andExpect(status().isCreated());

        String from = Instant.now().minus(1, ChronoUnit.DAYS).toString();
        String to = Instant.now().plus(1, ChronoUnit.DAYS).toString();

        mvc.perform(get("/payments/reconciliation").param("from", from).param("to", to)
                        .header("X-User-Id", "emp-1").header("X-User-Role", CASHIER))
                .andExpect(status().isForbidden());

        mvc.perform(get("/payments/reconciliation").param("from", from).param("to", to)
                        .header("X-User-Id", "mgr-1").header("X-User-Role", MANAGER))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.captured[?(@.method=='CASH')]").isNotEmpty())
                .andExpect(jsonPath("$.netIn").isNumber());
    }

    // ---- request builders -------------------------------------------------------------------

    private CreatePaymentRequest request(ReferenceType type, UUID referenceId, String total, SplitRequest... splits) {
        return new CreatePaymentRequest(null, type, referenceId, "KES", new BigDecimal(total), List.of(splits));
    }

    private static SplitRequest split(PaymentMethod method, String amount, String tendered, String phone, String token) {
        return new SplitRequest(method, new BigDecimal(amount),
                tendered == null ? null : new BigDecimal(tendered), phone, token);
    }

    private ResultActions send(MockHttpServletRequestBuilder builder, String role, String idempotencyKey, Object body)
            throws Exception {
        MockHttpServletRequestBuilder request = builder
                .contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(body))
                .header("X-User-Id", role.equals(MANAGER) ? "mgr-1" : "emp-1")
                .header("X-User-Role", role)
                .header("X-Till-Id", "till-1")
                .header("X-Request-Id", "req-" + UUID.randomUUID());
        if (idempotencyKey != null) {
            request.header("Idempotency-Key", idempotencyKey);
        }
        return mvc.perform(request);
    }

    private String idOf(MvcResult result) throws Exception {
        return field(result, "id");
    }

    private String field(MvcResult result, String... path) throws Exception {
        JsonNode node = json.readTree(result.getResponse().getContentAsString());
        for (String part : path) {
            node = node.path(part);
        }
        return node.asText();
    }

    private String field(MvcResult result, String listName, int index, String name) throws Exception {
        JsonNode node = json.readTree(result.getResponse().getContentAsString());
        return node.path(listName).path(index).path(name).asText();
    }

    private static String callbackJson(String checkoutId, int resultCode, int amount, String receipt) {
        return """
                {"Body":{"stkCallback":{"MerchantRequestID":"m-1","CheckoutRequestID":"%s","ResultCode":%d,
                "ResultDesc":"The service request is processed successfully.",
                "CallbackMetadata":{"Item":[{"Name":"Amount","Value":%d},
                {"Name":"MpesaReceiptNumber","Value":"%s"},{"Name":"PhoneNumber","Value":%s}]}}}}
                """.formatted(checkoutId, resultCode, amount, receipt, PHONE);
    }

    private static String failedCallbackJson(String checkoutId) {
        return """
                {"Body":{"stkCallback":{"MerchantRequestID":"m-2","CheckoutRequestID":"%s","ResultCode":1032,
                "ResultDesc":"Request cancelled by user"}}}
                """.formatted(checkoutId);
    }

    // ---- provider stubs ---------------------------------------------------------------------

    private void stubMpesaToken() {
        providers.server().expect(ExpectedCount.max(1), requestTo(containsString("/oauth/v1/generate")))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("{\"access_token\":\"mpesa-token\",\"expires_in\":\"3599\"}", MediaType.APPLICATION_JSON));
    }

    private void stubStkPush(String checkoutId, String responseCode) {
        String body = "0".equals(responseCode)
                ? "{\"MerchantRequestID\":\"m-1\",\"CheckoutRequestID\":\"" + checkoutId
                + "\",\"ResponseCode\":\"0\",\"ResponseDescription\":\"Success. Request accepted for processing\"}"
                : "{\"ResponseCode\":\"1\",\"ResponseDescription\":\"Insufficient balance\"}";
        providers.server().expect(requestTo("http://mpesa.test/mpesa/stkpush/v1/processrequest"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().string(containsString("\"PartyA\":\"" + PHONE + "\"")))
                .andRespond(withSuccess(body, MediaType.APPLICATION_JSON));
    }

    private void stubStripeCharge(String intentId) {
        providers.server().expect(requestTo("http://stripe.test/v1/payment_intents"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().string(containsString("amount=40000")))
                .andExpect(content().string(containsString("payment_method=pm_card_visa")))
                .andRespond(withSuccess("{\"id\":\"" + intentId + "\",\"status\":\"succeeded\"}", MediaType.APPLICATION_JSON));
    }

    private void stubStripeDecline() {
        providers.server().expect(requestTo("http://stripe.test/v1/payment_intents"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withStatus(HttpStatus.PAYMENT_REQUIRED)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"error\":{\"message\":\"Your card was declined.\",\"code\":\"card_declined\"}}"));
    }

    private void stubStripeRefund() {
        providers.server().expect(requestTo("http://stripe.test/v1/refunds"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().string(containsString("amount=15000")))
                .andRespond(withSuccess("{\"id\":\"re_" + UUID.randomUUID() + "\",\"status\":\"succeeded\"}", MediaType.APPLICATION_JSON));
    }

    private void stubPayPalToken() {
        providers.server().expect(ExpectedCount.max(1), requestTo("http://paypal.test/v1/oauth2/token"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("{\"access_token\":\"paypal-token\",\"expires_in\":32400}", MediaType.APPLICATION_JSON));
    }

    private void stubPayPalCreateOrder(String orderId) {
        String body = "{\"id\":\"" + orderId + "\",\"status\":\"CREATED\",\"links\":["
                + "{\"href\":\"https://paypal.test/approve/" + orderId + "\",\"rel\":\"payer-action\",\"method\":\"GET\"}]}";
        providers.server().expect(requestTo("http://paypal.test/v2/checkout/orders"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().string(containsString("\"value\":\"40.00\"")))
                .andRespond(withSuccess(body, MediaType.APPLICATION_JSON));
    }

    private void stubPayPalCapture(String orderId) {
        String body = "{\"id\":\"" + orderId + "\",\"status\":\"COMPLETED\",\"purchase_units\":[{\"payments\":{\"captures\":"
                + "[{\"id\":\"CAP-" + orderId + "\",\"status\":\"COMPLETED\"}]}}]}";
        providers.server().expect(requestTo("http://paypal.test/v2/checkout/orders/" + orderId + "/capture"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess(body, MediaType.APPLICATION_JSON));
    }
}
