package com.smartpos.payment.service;

import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.dto.SplitRequest;

import java.math.BigDecimal;

/**
 * One implementation per {@link PaymentMethod}. Each one owns the rules and provider calls for its method,
 * so {@link PaymentService} never branches on provider.
 */
public interface PaymentProcessor {

    PaymentMethod method();

    /** Rejects requests this method cannot handle (wrong direction, missing fields, disabled provider). */
    void validate(SplitRequest request, PaymentDirection direction, String currency);

    /** Copies method-specific request fields onto the split before anything is sent to a provider. */
    default void prepare(PaymentSplit split, SplitRequest request) {
        // most methods need nothing here
    }

    /** Starts the charge or payout. Provider declines are returned as FAILED, not thrown. */
    ProcessingResult initiate(PaymentSplit split, Payment payment, String paymentToken);

    /** Sends money back for an amount of a captured split. Throws if the provider refuses. */
    RefundOutcome refund(PaymentSplit split, BigDecimal amount);
}
