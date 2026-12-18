package com.smartpos.payment.domain;

/**
 * A payment is CAPTURED only when every split is captured and the splits sum to the total.
 * PARTIALLY_REFUNDED and REFUNDED are reached only from CAPTURED through refunds.
 */
public enum PaymentStatus {
    PENDING,
    CAPTURED,
    FAILED,
    CANCELLED,
    PARTIALLY_REFUNDED,
    REFUNDED;

    public boolean isFinal() {
        return this != PENDING;
    }
}
