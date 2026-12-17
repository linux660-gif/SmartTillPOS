package com.smartpos.payment.service;

import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.Refund;
import com.smartpos.payment.dto.RefundRequest;
import com.smartpos.payment.dto.RefundResponse;
import com.smartpos.payment.exception.ApiException;
import com.smartpos.payment.repository.PaymentRepository;
import com.smartpos.payment.repository.RefundRepository;
import com.smartpos.payment.security.Actor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Clock;
import java.time.Instant;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Refunds a captured split of a customer payment. The refund is tied to one split, so card money goes back
 * through the card and cash is handed back by hand. Manager or admin only (enforced in the controller).
 */
@Service
public class RefundService {

    private static final Logger log = LoggerFactory.getLogger(RefundService.class);

    private final PaymentRepository payments;
    private final RefundRepository refunds;
    private final Map<PaymentMethod, PaymentProcessor> processors;
    private final OutboxService outbox;
    private final Clock clock;

    public RefundService(PaymentRepository payments, RefundRepository refunds, List<PaymentProcessor> processors,
                         OutboxService outbox, Clock clock) {
        this.payments = payments;
        this.refunds = refunds;
        this.outbox = outbox;
        this.clock = clock;
        this.processors = new EnumMap<>(PaymentMethod.class);
        for (PaymentProcessor processor : processors) {
            this.processors.put(processor.method(), processor);
        }
    }

    @Transactional
    public RefundResponse refund(UUID paymentId, RefundRequest request, Actor actor) {
        Payment payment = payments.findByIdForUpdate(paymentId)
                .orElseThrow(() -> ApiException.notFound("Payment " + paymentId + " not found"));
        if (payment.getDirection() != PaymentDirection.IN) {
            throw ApiException.unprocessable("NOT_REFUNDABLE", "Only customer payments can be refunded");
        }
        if (payment.getStatus() != PaymentStatus.CAPTURED && payment.getStatus() != PaymentStatus.PARTIALLY_REFUNDED) {
            throw ApiException.conflict("PAYMENT_NOT_REFUNDABLE", "A payment that is " + payment.getStatus() + " cannot be refunded");
        }

        PaymentSplit split = resolveSplit(payment, request.splitId());
        BigDecimal amount = request.amount();
        if (amount.compareTo(split.refundable()) > 0) {
            throw ApiException.unprocessable("REFUND_EXCEEDS_SPLIT",
                    "Refund of " + amount.toPlainString() + " is more than the " + split.refundable().toPlainString()
                            + " still refundable on this " + split.getMethod() + " split");
        }

        RefundOutcome outcome;
        try {
            outcome = processors.get(split.getMethod()).refund(split, amount);
        } catch (RuntimeException ex) {
            log.warn("Refund of {} on split {} was refused: {}", amount, split.getId(), ex.getMessage());
            throw new ApiException(HttpStatus.BAD_GATEWAY, "PROVIDER_ERROR",
                    "The " + split.getMethod() + " provider refused the refund; nothing was changed", null);
        }

        Instant now = clock.instant();
        split.applyRefund(amount, now);
        payment.applyRefund(amount, now);
        Refund refund = refunds.save(new Refund(UUID.randomUUID(), payment, split, amount, request.reason(),
                outcome.status(), outcome.providerReference(), actor.userId(), now));
        outbox.record(payment, "payment.refunded", Map.of(
                "refund_id", refund.getId().toString(),
                "split_id", split.getId().toString(),
                "method", split.getMethod().name(),
                "amount", amount.toPlainString(),
                "refund_status", outcome.status().name()));
        return RefundResponse.from(refund);
    }

    @Transactional(readOnly = true)
    public List<RefundResponse> list(UUID paymentId) {
        if (!payments.existsById(paymentId)) {
            throw ApiException.notFound("Payment " + paymentId + " not found");
        }
        return refunds.findByPaymentIdOrderByCreatedAtAsc(paymentId).stream()
                .map(RefundResponse::from)
                .toList();
    }

    /** Without an explicit splitId the payment must have exactly one captured split with money left to refund. */
    private static PaymentSplit resolveSplit(Payment payment, UUID splitId) {
        List<PaymentSplit> captured = payment.getSplits().stream().filter(PaymentSplit::isCaptured).toList();
        if (splitId != null) {
            return captured.stream()
                    .filter(split -> split.getId().equals(splitId))
                    .findFirst()
                    .orElseThrow(() -> ApiException.unprocessable("SPLIT_NOT_CAPTURED",
                            "Split " + splitId + " is not a captured split of this payment"));
        }
        if (captured.size() != 1) {
            throw ApiException.unprocessable("SPLIT_REQUIRED",
                    "This payment has " + captured.size() + " captured splits; send splitId to choose one");
        }
        return captured.get(0);
    }
}
