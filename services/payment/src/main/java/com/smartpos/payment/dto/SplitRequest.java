package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentMethod;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.math.BigDecimal;

/**
 * One tender line. Fields are method-specific:
 * CASH needs {@code tenderedAmount} (IN only), MPESA needs {@code customerPhone} (254XXXXXXXXX),
 * CARD needs {@code paymentToken} (a Stripe PaymentMethod id from the UI; card numbers never reach this service),
 * PAYPAL needs nothing extra.
 */
public record SplitRequest(
        @NotNull PaymentMethod method,
        @NotNull @DecimalMin(value = "0.01") @Digits(integer = 17, fraction = 2) BigDecimal amount,
        @DecimalMin(value = "0.00") @Digits(integer = 17, fraction = 2) BigDecimal tenderedAmount,
        @Size(max = 16) String customerPhone,
        @Size(max = 255) String paymentToken
) {
}
