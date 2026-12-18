package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;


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
