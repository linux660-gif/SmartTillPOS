package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.ReferenceType;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

import java.math.BigDecimal;
import java.util.List;
import java.util.UUID;

/**
 * Creates a payment for a sale (IN) or a supplier invoice (OUT).
 * Splits must add up to {@code totalAmount} exactly.
 */
public record CreatePaymentRequest(
        PaymentDirection direction,
        @NotNull ReferenceType referenceType,
        @NotNull UUID referenceId,
        @Pattern(regexp = "[A-Z]{3}", message = "currency must be an ISO 4217 code") String currency,
        @NotNull @DecimalMin(value = "0.01") @Digits(integer = 17, fraction = 2) BigDecimal totalAmount,
        @NotEmpty @Size(max = 10) List<@Valid @NotNull SplitRequest> splits
) {
}
