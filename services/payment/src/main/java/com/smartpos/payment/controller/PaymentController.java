package com.smartpos.payment.controller;

import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.ReferenceType;
import com.smartpos.payment.dto.CreatePaymentRequest;
import com.smartpos.payment.dto.PaymentResponse;
import com.smartpos.payment.dto.ReconciliationResponse;
import com.smartpos.payment.dto.RefundRequest;
import com.smartpos.payment.dto.RefundResponse;
import com.smartpos.payment.exception.ApiException;
import com.smartpos.payment.security.Actor;
import com.smartpos.payment.service.PaymentService;
import com.smartpos.payment.service.RefundService;
import com.smartpos.payment.service.ReconciliationService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/payments")
@Tag(name = "Payments", description = "Take payments, cancel them, refund them and reconcile")
public class PaymentController {

    private static final int MAX_IDEMPOTENCY_KEY = 128;
    private static final int MAX_CORRELATION_ID = 64;

    private final PaymentService payments;
    private final RefundService refunds;
    private final ReconciliationService reconciliation;

    public PaymentController(PaymentService payments, RefundService refunds, ReconciliationService reconciliation) {
        this.payments = payments;
        this.refunds = refunds;
        this.reconciliation = reconciliation;
    }

    @PostMapping
    @Operation(summary = "Take a payment (IN) or record a supplier payout (OUT)",
            description = "Splits must add up to totalAmount. Send Idempotency-Key to make retries safe. "
                    + "Returns 201 when pending or captured, 200 on an idempotent replay, 402 when declined.")
    public ResponseEntity<PaymentResponse> create(@Valid @RequestBody CreatePaymentRequest request,
                                                  @AuthenticationPrincipal Actor actor,
                                                  @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
                                                  @RequestHeader(value = "X-Request-Id", required = false) String requestId) {
        String key = blankToNull(idempotencyKey);
        if (key != null && key.length() > MAX_IDEMPOTENCY_KEY) {
            throw ApiException.badRequest("IDEMPOTENCY_KEY_TOO_LONG", "Idempotency-Key may be at most 128 characters");
        }
        PaymentService.CreateResult result = payments.create(request, actor, key, clip(requestId, MAX_CORRELATION_ID));
        if (result.status() == PaymentStatus.FAILED) {
            throw declined(result);
        }
        if (result.replayed()) {
            return ResponseEntity.ok().header("Idempotent-Replayed", "true").body(result.payment());
        }
        return ResponseEntity.status(HttpStatus.CREATED).body(result.payment());
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get a payment with its splits")
    public PaymentResponse get(@PathVariable UUID id) {
        return payments.get(id);
    }

    @GetMapping
    @Operation(summary = "List payments for a sale or supplier invoice")
    public List<PaymentResponse> list(@RequestParam ReferenceType referenceType, @RequestParam UUID referenceId) {
        return payments.listForReference(referenceType, referenceId);
    }

    @PostMapping("/{id}/cancel")
    @Operation(summary = "Cancel a pending payment and reverse anything already captured")
    public PaymentResponse cancel(@PathVariable UUID id, @AuthenticationPrincipal Actor actor) {
        return payments.cancel(id, actor);
    }

    @PostMapping("/paypal/orders/{orderId}/capture")
    @Operation(summary = "Capture a PayPal order after the buyer approves it")
    public PaymentResponse capturePayPal(@PathVariable String orderId) {
        PaymentResponse response = payments.capturePayPal(orderId);
        if (response.status() == PaymentStatus.FAILED) {
            throw new ApiException(HttpStatus.PAYMENT_REQUIRED, "PAYMENT_DECLINED", response.failureReason(), response);
        }
        return response;
    }

    @GetMapping("/{id}/refunds")
    @Operation(summary = "List refunds made against a payment")
    public List<RefundResponse> listRefunds(@PathVariable UUID id) {
        return refunds.list(id);
    }

    @PostMapping("/{id}/refunds")
    @PreAuthorize("hasAnyRole('ADMIN','MANAGER')")
    @Operation(summary = "Refund part or all of a captured split (manager or admin)")
    public ResponseEntity<RefundResponse> refund(@PathVariable UUID id,
                                                 @Valid @RequestBody RefundRequest request,
                                                 @AuthenticationPrincipal Actor actor) {
        return ResponseEntity.status(HttpStatus.CREATED).body(refunds.refund(id, request, actor));
    }

    @GetMapping("/reconciliation")
    @PreAuthorize("hasAnyRole('ADMIN','MANAGER')")
    @Operation(summary = "Captured money and refunds per method for a period (manager or admin)")
    public ReconciliationResponse reconciliation(@RequestParam Instant from, @RequestParam Instant to) {
        return reconciliation.report(from, to);
    }

    private static ApiException declined(PaymentService.CreateResult result) {
        String reason = result.failureReason() == null ? "Payment was declined" : result.failureReason();
        return new ApiException(HttpStatus.PAYMENT_REQUIRED, "PAYMENT_DECLINED", reason, result.payment());
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }

    private static String clip(String value, int max) {
        if (value == null || value.isBlank()) {
            return null;
        }
        return value.length() <= max ? value : value.substring(0, max);
    }
}
