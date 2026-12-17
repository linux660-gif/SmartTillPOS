package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.SplitStatus;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/** Customer phone numbers and payment tokens are deliberately not returned. */
public record SplitResponse(
        UUID id,
        int sequenceNo,
        PaymentMethod method,
        SplitStatus status,
        BigDecimal amount,
        BigDecimal tenderedAmount,
        BigDecimal changeAmount,
        BigDecimal refundedAmount,
        String providerReference,
        String redirectUrl,
        String failureReason,
        Instant capturedAt
) {

    public static SplitResponse from(PaymentSplit split) {
        return new SplitResponse(
                split.getId(),
                split.getSequenceNo(),
                split.getMethod(),
                split.getStatus(),
                split.getAmount(),
                split.getTenderedAmount(),
                split.getChangeAmount(),
                split.getRefundedAmount(),
                split.getProviderReference(),
                split.getRedirectUrl(),
                split.getFailureReason(),
                split.getCapturedAt()
        );
    }
}
