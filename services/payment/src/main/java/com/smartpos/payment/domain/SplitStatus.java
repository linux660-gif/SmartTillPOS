package com.smartpos.payment.domain;

public enum SplitStatus {
    PENDING,
    CAPTURED,
    FAILED,
    CANCELLED,
    REVERSED,
    NEEDS_REVIEW
}
