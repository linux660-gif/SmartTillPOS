package com.smartpos.payment.domain;


public enum PaymentMethod {
    CASH,
    CARD,
    MPESA,
    PAYPAL;

    public boolean isAsync() {
        return this == MPESA || this == PAYPAL;
    }
}
