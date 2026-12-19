package com.smartpos.payment.domain;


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
