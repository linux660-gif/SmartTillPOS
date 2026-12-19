package com.smartpos.payment.dto;

import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.ReferenceType;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record PaymentResponse(
        UUID id,
        PaymentDirection direction,
        PaymentStatus status,
        ReferenceType referenceType,
        UUID referenceId,
        String currency,
        BigDecimal totalAmount,
        BigDecimal refundedAmount,
        String tillId,
        String failureReason,
        Instant createdAt,
        Instant completedAt,
        List<SplitResponse> splits
) {

    public static PaymentResponse from(Payment payment) {
        return new PaymentResponse(
                payment.getId(),
                payment.getDirection(),
                payment.getStatus(),
                payment.getReferenceType(),
                payment.getReferenceId(),
                payment.getCurrency(),
                payment.getTotalAmount(),
                payment.getRefundedAmount(),
                payment.getTillId(),
                payment.getFailureReason(),
                payment.getCreatedAt(),
                payment.getCompletedAt(),
                payment.getSplits().stream().map(SplitResponse::from).toList()
        );
    }
}
