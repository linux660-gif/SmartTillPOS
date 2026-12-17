package com.smartpos.payment.service;

/** A provider answered in a way we cannot use (bad token response, refund refused, unexpected status). */
public class ProviderException extends RuntimeException {

    public ProviderException(String message) {
        super(message);
    }

    public ProviderException(String message, Throwable cause) {
        super(message, cause);
    }
}
