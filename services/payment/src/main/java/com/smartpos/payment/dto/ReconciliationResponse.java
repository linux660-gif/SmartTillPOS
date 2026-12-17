package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;

/**
 * Captured money and refunds for a period, grouped by method, for till close-out and supplier payment checks.
 * {@code netIn} is captured IN minus refunds; {@code netOut} is captured OUT.
 */
public record ReconciliationResponse(
        Instant from,
        Instant to,
        List<CaptureLine> captured,
        List<RefundLine> refunded,
        BigDecimal netIn,
        BigDecimal netOut,
        long splitsNeedingReview
) {

    public record CaptureLine(PaymentDirection direction, PaymentMethod method, long count, BigDecimal total) {
    }

    public record RefundLine(PaymentMethod method, long count, BigDecimal total) {
    }
}
