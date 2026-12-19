package com.smartpos.payment.service;

import com.smartpos.payment.domain.RefundStatus;

public record RefundOutcome(RefundStatus status, String providerReference) {
}
