package com.smartpos.payment.service;

import com.smartpos.payment.domain.SplitStatus;

/** What a processor reports after starting a split: captured now, waiting for the customer, or declined. */
public record ProcessingResult(
        SplitStatus status,
        String providerReference,
        String captureReference,
        String redirectUrl,
        String failureReason
) {

    public static ProcessingResult captured(String providerReference, String captureReference) {
        return new ProcessingResult(SplitStatus.CAPTURED, providerReference, captureReference, null, null);
    }

    public static ProcessingResult pending(String providerReference, String redirectUrl) {
        return new ProcessingResult(SplitStatus.PENDING, providerReference, null, redirectUrl, null);
    }

    public static ProcessingResult failed(String reason) {
        return new ProcessingResult(SplitStatus.FAILED, null, null, null, reason);
    }
}
