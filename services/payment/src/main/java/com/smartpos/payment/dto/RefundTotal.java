package com.smartpos.payment.dto;

import com.smartpos.payment.domain.PaymentMethod;

import java.math.BigDecimal;


public record RefundTotal(PaymentMethod method, Long count, BigDecimal total) {
}
