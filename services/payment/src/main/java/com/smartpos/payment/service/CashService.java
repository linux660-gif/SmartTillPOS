package com.smartpos.payment.service;

import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.PaymentMethod;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.RefundStatus;
import com.smartpos.payment.dto.SplitRequest;
import com.smartpos.payment.exception.ApiException;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;

/**
 * Cash is settled locally, so a cash split is captured as soon as the till accepts it.
 * Change is worked out here; the cashier hands it over at the till.
 */
@Service
public class CashService implements PaymentProcessor {

    @Override
    public PaymentMethod method() {
        return PaymentMethod.CASH;
    }

    @Override
    public void validate(SplitRequest request, PaymentDirection direction, String currency) {
        if (direction == PaymentDirection.IN) {
            if (request.tenderedAmount() == null) {
                throw ApiException.unprocessable("CASH_TENDER_REQUIRED", "Cash payments need the amount tendered");
            }
            if (request.tenderedAmount().compareTo(request.amount()) < 0) {
                throw ApiException.unprocessable("CASH_TENDER_INSUFFICIENT", "Amount tendered is less than the split amount");
            }
        } else if (request.tenderedAmount() != null) {
            throw ApiException.unprocessable("CASH_TENDER_NOT_ALLOWED", "Cash payouts do not take an amount tendered");
        }
    }

    @Override
    public void prepare(PaymentSplit split, SplitRequest request) {
        if (request.tenderedAmount() != null) {
            split.setCashTender(request.tenderedAmount(), request.tenderedAmount().subtract(request.amount()));
        }
    }

    @Override
    public ProcessingResult initiate(PaymentSplit split, Payment payment, String paymentToken) {
        return ProcessingResult.captured(null, null);
    }

    /** Cash goes back by hand; the till records it as refunded so the drawer count reconciles. */
    @Override
    public RefundOutcome refund(PaymentSplit split, BigDecimal amount) {
        return new RefundOutcome(RefundStatus.COMPLETED, null);
    }
}
