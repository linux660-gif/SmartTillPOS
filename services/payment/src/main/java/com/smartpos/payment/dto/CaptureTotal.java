package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;

import java.math.BigDecimal;

/** Row type for the reconciliation query (JPQL constructor expression). */
public record CaptureTotal(PaymentDirection direction, PaymentMethod method, Long count, BigDecimal total) {
}
