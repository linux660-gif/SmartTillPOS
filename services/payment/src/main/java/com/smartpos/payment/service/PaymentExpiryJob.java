package com.smartpos.payment.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** Cancels payments that have waited on a customer (M-Pesa PIN, PayPal approval) for longer than the timeout. */
@Component
public class PaymentExpiryJob {

    private static final Logger log = LoggerFactory.getLogger(PaymentExpiryJob.class);

    private final PaymentService payments;

    public PaymentExpiryJob(PaymentService payments) {
        this.payments = payments;
    }

    @Scheduled(fixedDelayString = "${payment.expiry.interval-ms:60000}")
    public void run() {
        int expired = payments.expireStalePayments();
        if (expired > 0) {
            log.info("Cancelled {} stale pending payment(s)", expired);
        }
    }
}
