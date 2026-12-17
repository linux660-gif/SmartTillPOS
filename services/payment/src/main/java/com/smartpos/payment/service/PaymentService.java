package com.smartpos.payment.service;

import com.smartpos.payment.config.PaymentProperties;
import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.RefundStatus;
import com.smartpos.payment.domain.ReferenceType;
import com.smartpos.payment.domain.SplitStatus;
import com.smartpos.payment.dto.CreatePaymentRequest;
import com.smartpos.payment.dto.PaymentResponse;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.exception.ApiException;
import com.smartpos.payment.repository.PaymentRepository;
import com.smartpos.payment.repository.PaymentSplitRepository;
import com.smartpos.payment.security.Actor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.time.Instant;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * Payment lifecycle. A payment is CAPTURED only when every split is captured and they add up to the total.
 * If any split fails, the payment ends FAILED and the splits already captured are reversed, so a payment is
 * all-or-nothing. Splits are processed synchronous-first, so a card decline stops before an M-Pesa prompt is sent.
 * At most one split per payment can wait on the customer (M-Pesa or PayPal), which keeps the reversal rules simple.
 */
@Service
public class PaymentService {

    private static final Logger log = LoggerFactory.getLogger(PaymentService.class);
    private static final HexFormat HEX = HexFormat.of();

    private final PaymentRepository payments;
    private final PaymentSplitRepository splits;
    private final Map<PaymentMethod, PaymentProcessor> processors;
    private final PayPalService paypal;
    private final OutboxService outbox;
    private final PaymentProperties properties;
    private final Clock clock;

    public PaymentService(PaymentRepository payments, PaymentSplitRepository splits,
                          List<PaymentProcessor> processors, PayPalService paypal, OutboxService outbox,
                          PaymentProperties properties, Clock clock) {
        this.payments = payments;
        this.splits = splits;
        this.paypal = paypal;
        this.outbox = outbox;
        this.properties = properties;
        this.clock = clock;
        this.processors = new EnumMap<>(PaymentMethod.class);
        for (PaymentProcessor processor : processors) {
            this.processors.put(processor.method(), processor);
        }
    }

    /** Result of a create call. {@code replayed} is true when an earlier request with the same Idempotency-Key answered. */
    public record CreateResult(PaymentResponse payment, PaymentStatus status, String failureReason, boolean replayed) {
    }

    @Transactional
    public CreateResult create(CreatePaymentRequest request, Actor actor, String idempotencyKey, String correlationId) {
        PaymentDirection direction = request.direction() == null ? PaymentDirection.IN : request.direction();
        if (direction == PaymentDirection.OUT && !actor.isManager()) {
            throw ApiException.forbidden("Supplier payouts need a manager or admin");
        }
        String currency = request.currency() == null ? properties.getDefaultCurrency() : request.currency();
        validateTotals(request);
        String requestHash = requestHash(request, direction, currency);

        if (idempotencyKey != null) {
            Optional<Payment> existing = payments.findByIdempotencyKey(idempotencyKey);
            if (existing.isPresent()) {
                if (!requestHash.equals(existing.get().getRequestHash())) {
                    throw ApiException.conflict("IDEMPOTENCY_KEY_REUSED",
                            "This Idempotency-Key was already used for a different payment");
                }
                Payment replay = existing.get();
                return new CreateResult(PaymentResponse.from(replay), replay.getStatus(), replay.getFailureReason(), true);
            }
        }

        for (SplitRequest split : request.splits()) {
            processorFor(split.method()).validate(split, direction, currency);
        }

        Instant now = clock.instant();
        Payment payment = new Payment(UUID.randomUUID(), direction, request.referenceType(), request.referenceId(),
                currency, request.totalAmount(), actor.tillId(), actor.userId(), idempotencyKey, requestHash,
                correlationId, now);
        Map<UUID, SplitRequest> requestBySplit = new HashMap<>();
        int sequence = 1;
        for (SplitRequest splitRequest : request.splits()) {
            PaymentSplit split = payment.addSplit(sequence++, splitRequest.method(), splitRequest.amount(), now);
            processorFor(splitRequest.method()).prepare(split, splitRequest);
            requestBySplit.put(split.getId(), splitRequest);
        }
        payment = payments.saveAndFlush(payment);

        List<PaymentSplit> ordered = payment.getSplits().stream()
                .sorted(Comparator.comparing((PaymentSplit s) -> s.getMethod().isAsync())
                        .thenComparingInt(PaymentSplit::getSequenceNo))
                .toList();
        for (PaymentSplit split : ordered) {
            if (!payment.isPending()) {
                split.markCancelled("Not processed: payment ended earlier", now);
                continue;
            }
            ProcessingResult result = attempt(split, payment, requestBySplit.get(split.getId()).paymentToken());
            applyResult(split, result, now);
            if (result.status() == SplitStatus.FAILED) {
                endPayment(payment, PaymentStatus.FAILED, result.failureReason(), now);
            }
        }
        completeIfFullyCaptured(payment, now);

        return new CreateResult(PaymentResponse.from(payment), payment.getStatus(), payment.getFailureReason(), false);
    }

    @Transactional(readOnly = true)
    public PaymentResponse get(UUID id) {
        return payments.findById(id)
                .map(PaymentResponse::from)
                .orElseThrow(() -> ApiException.notFound("Payment " + id + " not found"));
    }

    @Transactional(readOnly = true)
    public List<PaymentResponse> listForReference(ReferenceType referenceType, UUID referenceId) {
        return payments.findByReferenceTypeAndReferenceIdOrderByCreatedAtDesc(referenceType, referenceId).stream()
                .map(PaymentResponse::from)
                .toList();
    }

    /** Cashier stops a payment that is still waiting (for example the customer walked away from the M-Pesa prompt). */
    @Transactional
    public PaymentResponse cancel(UUID id, Actor actor) {
        Payment payment = findForUpdate(id);
        if (!payment.isPending()) {
            throw ApiException.conflict("PAYMENT_NOT_PENDING",
                    "Only pending payments can be cancelled; this one is " + payment.getStatus());
        }
        endPayment(payment, PaymentStatus.CANCELLED, "Cancelled by " + actor.userId(), clock.instant());
        return PaymentResponse.from(payment);
    }

    /** Called after the buyer approves a PayPal order. Captures the order and settles the split. */
    @Transactional
    public PaymentResponse capturePayPal(String orderId) {
        PaymentSplit split = splits.findByProviderReference(orderId)
                .filter(candidate -> candidate.getMethod() == PaymentMethod.PAYPAL)
                .orElseThrow(() -> ApiException.notFound("No PayPal order " + orderId));
        Payment payment = findForUpdate(split.getPayment().getId());
        if (!payment.isPending() || split.getStatus() != SplitStatus.PENDING) {
            throw ApiException.conflict("PAYMENT_NOT_PENDING", "This PayPal order is no longer waiting for approval");
        }
        Instant now = clock.instant();
        ProcessingResult result = paypal.capture(orderId);
        if (result.status() == SplitStatus.CAPTURED) {
            split.recordProviderIds(null, result.captureReference(), null);
            split.markCaptured(now);
            completeIfFullyCaptured(payment, now);
        } else {
            split.markFailed(result.failureReason(), now);
            endPayment(payment, PaymentStatus.FAILED, result.failureReason(), now);
        }
        return PaymentResponse.from(payment);
    }

    /**
     * Applies a Daraja STK callback. Safaricom can retry, so a split that has already settled is ignored.
     * A success that arrives after the payment ended is kept as NEEDS_REVIEW, not dropped, because the money moved.
     */
    @Transactional
    public void applyMpesaResult(MpesaService.CallbackResult callback) {
        Optional<PaymentSplit> found = splits.findByProviderReference(callback.checkoutRequestId());
        if (found.isEmpty()) {
            log.warn("M-Pesa callback for unknown CheckoutRequestID {} (ResultCode {})",
                    callback.checkoutRequestId(), callback.resultCode());
            return;
        }
        PaymentSplit split = found.get();
        Payment payment = findForUpdate(split.getPayment().getId());
        Instant now = clock.instant();

        if (split.getStatus() != SplitStatus.PENDING && split.getStatus() != SplitStatus.CANCELLED) {
            log.info("Ignoring duplicate M-Pesa callback for split {} (already {})", split.getId(), split.getStatus());
            return;
        }

        if (callback.success()) {
            if (!payment.isPending() || split.getStatus() == SplitStatus.CANCELLED) {
                split.recordProviderIds(null, null, callback.receipt());
                split.markNeedsReview("Customer paid after the payment ended (" + payment.getStatus()
                        + "). Receipt " + callback.receipt() + " needs a refund or allocation", now);
                log.warn("Late M-Pesa success for split {} needs review", split.getId());
                return;
            }
            if (callback.amount() != null && callback.amount().compareTo(split.getAmount()) != 0) {
                split.recordProviderIds(null, null, callback.receipt());
                split.markNeedsReview("M-Pesa paid " + callback.amount() + " but the split is " + split.getAmount(), now);
                endPayment(payment, PaymentStatus.FAILED, "M-Pesa amount mismatch", now);
                return;
            }
            split.recordProviderIds(null, null, callback.receipt());
            split.markCaptured(now);
            completeIfFullyCaptured(payment, now);
            return;
        }

        if (split.getStatus() == SplitStatus.CANCELLED) {
            log.info("M-Pesa failure for split {} after the payment ended; nothing to do", split.getId());
            return;
        }
        split.markFailed(callback.resultDesc(), now);
        if (payment.isPending()) {
            endPayment(payment, PaymentStatus.FAILED, "M-Pesa: " + callback.resultDesc(), now);
        }
    }

    /** Cancels pending payments older than the timeout. Called by PaymentExpiryJob. */
    @Transactional
    public int expireStalePayments() {
        Instant cutoff = clock.instant().minus(properties.getPendingTimeout());
        int expired = 0;
        for (Payment candidate : payments.findByStatusAndCreatedAtBefore(PaymentStatus.PENDING, cutoff)) {
            Payment payment = findForUpdate(candidate.getId());
            if (payment.isPending()) {
                endPayment(payment, PaymentStatus.CANCELLED, "Timed out waiting for the customer", clock.instant());
                expired++;
            }
        }
        return expired;
    }

    private Payment findForUpdate(UUID id) {
        return payments.findByIdForUpdate(id)
                .orElseThrow(() -> ApiException.notFound("Payment " + id + " not found"));
    }

    private ProcessingResult attempt(PaymentSplit split, Payment payment, String paymentToken) {
        try {
            return processorFor(split.getMethod()).initiate(split, payment, paymentToken);
        } catch (RuntimeException ex) {
            log.error("Processor {} failed for split {}", split.getMethod(), split.getId(), ex);
            return ProcessingResult.failed(split.getMethod() + " processing error");
        }
    }

    private static void applyResult(PaymentSplit split, ProcessingResult result, Instant now) {
        switch (result.status()) {
            case CAPTURED -> {
                split.recordProviderIds(result.providerReference(), result.captureReference(), null);
                split.markCaptured(now);
            }
            case PENDING -> split.markPending(result.providerReference(), result.redirectUrl(), now);
            case FAILED -> split.markFailed(result.failureReason(), now);
            default -> throw new IllegalStateException("Unexpected processor status " + result.status());
        }
    }

    /** Ends a payment: cancels splits that never settled and reverses the ones that did. */
    private void endPayment(Payment payment, PaymentStatus endStatus, String reason, Instant now) {
        for (PaymentSplit split : payment.getSplits()) {
            switch (split.getStatus()) {
                case PENDING -> split.markCancelled("Payment ended: " + reason, now);
                case CAPTURED -> reverse(split, now);
                default -> {
                    // FAILED, CANCELLED, REVERSED and NEEDS_REVIEW splits are already final
                }
            }
        }
        payment.markEnded(endStatus, reason, now);
        log.info("Payment {} ended as {}: {}", payment.getId(), endStatus, reason);
    }

    private void reverse(PaymentSplit split, Instant now) {
        BigDecimal remaining = split.refundable();
        if (remaining.signum() <= 0) {
            split.markReversed(now);
            return;
        }
        try {
            RefundOutcome outcome = processorFor(split.getMethod()).refund(split, remaining);
            if (outcome.status() == RefundStatus.MANUAL_REQUIRED) {
                split.markNeedsReview("Captured " + split.getMethod() + " needs a manual reversal", now);
            } else {
                split.markReversed(now);
            }
        } catch (RuntimeException ex) {
            log.error("Could not reverse captured split {} ({}); needs review", split.getId(), split.getMethod(), ex);
            split.markNeedsReview("Automatic reversal failed: " + ex.getMessage(), now);
        }
    }

    private void completeIfFullyCaptured(Payment payment, Instant now) {
        if (!payment.isPending() || payment.getSplits().isEmpty()) {
            return;
        }
        boolean allCaptured = payment.getSplits().stream().allMatch(PaymentSplit::isCaptured);
        if (!allCaptured) {
            return;
        }
        BigDecimal captured = payment.getSplits().stream()
                .map(PaymentSplit::getAmount)
                .reduce(BigDecimal.ZERO, BigDecimal::add);
        if (captured.compareTo(payment.getTotalAmount()) != 0) {
            throw new IllegalStateException("Captured splits " + captured + " do not match total " + payment.getTotalAmount());
        }
        payment.markCaptured(now);
        outbox.record(payment, "payment.captured", Map.of());
        log.info("Payment {} captured for {} {}", payment.getId(), payment.getCurrency(), payment.getTotalAmount());
    }

    private void validateTotals(CreatePaymentRequest request) {
        BigDecimal sum = request.splits().stream()
                .map(SplitRequest::amount)
                .reduce(BigDecimal.ZERO, BigDecimal::add);
        if (sum.compareTo(request.totalAmount()) != 0) {
            throw ApiException.unprocessable("SPLITS_DO_NOT_MATCH_TOTAL",
                    "Splits add up to " + sum.toPlainString() + " but totalAmount is " + request.totalAmount().toPlainString());
        }
        long waitingOnCustomer = request.splits().stream().filter(split -> split.method().isAsync()).count();
        if (waitingOnCustomer > 1) {
            throw ApiException.unprocessable("ONE_CUSTOMER_APPROVAL_PER_PAYMENT",
                    "A payment can include at most one M-Pesa or PayPal split; create a separate payment for the other");
        }
    }

    private static String requestHash(CreatePaymentRequest request, PaymentDirection direction, String currency) {
        StringBuilder canonical = new StringBuilder()
                .append(direction).append('|')
                .append(request.referenceType()).append('|')
                .append(request.referenceId()).append('|')
                .append(currency).append('|')
                .append(request.totalAmount().toPlainString());
        for (SplitRequest split : request.splits()) {
            canonical.append('|').append(split.method()).append(':')
                    .append(split.amount().toPlainString()).append(':')
                    .append(split.tenderedAmount() == null ? "" : split.tenderedAmount().toPlainString()).append(':')
                    .append(split.customerPhone() == null ? "" : split.customerPhone()).append(':')
                    .append(split.paymentToken() == null ? "" : split.paymentToken());
        }
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(canonical.toString().getBytes(StandardCharsets.UTF_8));
            return HEX.formatHex(digest);
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException("SHA-256 is not available", ex);
        }
    }

    private PaymentProcessor processorFor(PaymentMethod method) {
        PaymentProcessor processor = processors.get(method);
        if (processor == null) {
            throw ApiException.badRequest("UNSUPPORTED_METHOD", "Payment method " + method.name().toLowerCase(Locale.ROOT) + " is not supported");
        }
        return processor;
    }
}
