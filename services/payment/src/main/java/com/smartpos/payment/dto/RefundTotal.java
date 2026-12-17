package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentMethod;

import java.math.BigDecimal;

/** Row type for the reconciliation query (JPQL constructor expression). */
public record RefundTotal(PaymentMethod method, Long count, BigDecimal total) {
}
