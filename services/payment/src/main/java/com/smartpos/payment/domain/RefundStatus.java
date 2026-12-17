package com.smartpos.payment.domain;

public enum RefundStatus {
    /** The processor confirmed the money went back (cash handed back, Stripe or PayPal refund accepted). */
    COMPLETED,
    /** No API exists for this method here (M-Pesa reversal needs a Daraja security credential); someone must do it. */
    MANUAL_REQUIRED
}
