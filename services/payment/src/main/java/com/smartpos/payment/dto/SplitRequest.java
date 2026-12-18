package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentMethod;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.math.BigDecimal;


public record SplitRequest(
        @NotNull PaymentMethod method,
        @NotNull @DecimalMin(value = "0.01") @Digits(integer = 17, fraction = 2) BigDecimal amount,
        @DecimalMin(value = "0.00") @Digits(integer = 17, fraction = 2) BigDecimal tenderedAmount,
        @Size(max = 16) String customerPhone,
        @Size(max = 255) String paymentToken
) {
}
