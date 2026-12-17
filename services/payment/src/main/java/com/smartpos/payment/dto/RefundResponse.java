package com.smartpos.payment.dto;

import com.smartpos.payment.domain.Refund;
import com.smartpos.payment.domain.RefundStatus;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record RefundResponse(
        UUID id,
        UUID paymentId,
        UUID splitId,
        BigDecimal amount,
        String reason,
        RefundStatus status,
        String providerReference,
        String createdBy,
        Instant createdAt
) {

    public static RefundResponse from(Refund refund) {
        return new RefundResponse(
                refund.getId(),
                refund.getPayment().getId(),
                refund.getSplit().getId(),
                refund.getAmount(),
                refund.getReason(),
                refund.getStatus(),
                refund.getProviderReference(),
                refund.getCreatedBy(),
                refund.getCreatedAt()
        );
    }
}
