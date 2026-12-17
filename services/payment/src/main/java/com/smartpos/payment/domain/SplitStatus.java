package com.smartpos.payment.domain;

public enum SplitStatus {
    PENDING,
    CAPTURED,
    FAILED,
    /** Never captured because the payment ended before this split was reached or settled. */
    CANCELLED,
    /** Captured, then undone because the payment failed. Cash is handed back by hand; cards are refunded. */
    REVERSED,
    /** Money moved but the outcome does not match the payment (for example a late M-Pesa success). Needs a person. */
    NEEDS_REVIEW
}
