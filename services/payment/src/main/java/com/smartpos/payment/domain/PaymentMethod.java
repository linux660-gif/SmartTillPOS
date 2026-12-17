package com.smartpos.payment.domain;

/** How a split is settled. CARD is processed by Stripe; PAYPAL by PayPal Orders v2; MPESA by Daraja STK push. */
public enum PaymentMethod {
    CASH,
    CARD,
    MPESA,
    PAYPAL;

    /** Asynchronous methods need the customer to act (enter PIN, approve) and finish after the request returns. */
    public boolean isAsync() {
        return this == MPESA || this == PAYPAL;
    }
}
