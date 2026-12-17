package com.smartpos.payment.service;

import com.smartpos.payment.domain.PaymentDirection;
import com.smartpos.payment.domain.SplitStatus;
import com.smartpos.payment.dto.CaptureTotal;
import com.smartpos.payment.dto.ReconciliationResponse;
import com.smartpos.payment.dto.ReconciliationResponse.CaptureLine;
import com.smartpos.payment.dto.ReconciliationResponse.RefundLine;
import com.smartpos.payment.dto.RefundTotal;
import com.smartpos.payment.exception.ApiException;
import com.smartpos.payment.repository.PaymentSplitRepository;
import com.smartpos.payment.repository.RefundRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.util.List;

/** Captured money and refunds per method for a period (till close-out and supplier payment checks). */
@Service
public class ReconciliationService {

    private static final Duration MAX_PERIOD = Duration.ofDays(366);

    private final PaymentSplitRepository splits;
    private final RefundRepository refunds;

    public ReconciliationService(PaymentSplitRepository splits, RefundRepository refunds) {
        this.splits = splits;
        this.refunds = refunds;
    }

    @Transactional(readOnly = true)
    public ReconciliationResponse report(Instant from, Instant to) {
        if (!from.isBefore(to)) {
            throw ApiException.badRequest("INVALID_PERIOD", "'from' must be before 'to'");
        }
        if (Duration.between(from, to).compareTo(MAX_PERIOD) > 0) {
            throw ApiException.badRequest("PERIOD_TOO_LONG", "A reconciliation report covers at most 366 days");
        }

        List<CaptureLine> captured = splits.captureTotals(from, to).stream()
                .map(total -> new CaptureLine(total.direction(), total.method(), count(total), orZero(total.total())))
                .toList();
        List<RefundLine> refunded = refunds.refundTotals(from, to).stream()
                .map(total -> new RefundLine(total.method(), count(total.count()), orZero(total.total())))
                .toList();

        BigDecimal capturedIn = sumCaptured(captured, PaymentDirection.IN);
        BigDecimal capturedOut = sumCaptured(captured, PaymentDirection.OUT);
        BigDecimal refundedTotal = refunded.stream()
                .map(RefundLine::total)
                .reduce(BigDecimal.ZERO, BigDecimal::add);

        return new ReconciliationResponse(from, to, captured, refunded,
                capturedIn.subtract(refundedTotal), capturedOut,
                splits.countByStatus(SplitStatus.NEEDS_REVIEW));
    }

    private static long count(CaptureTotal total) {
        return count(total.count());
    }

    private static long count(Long value) {
        return value == null ? 0L : value;
    }

    private static BigDecimal orZero(BigDecimal value) {
        return value == null ? BigDecimal.ZERO : value;
    }

    private static BigDecimal sumCaptured(List<CaptureLine> lines, PaymentDirection direction) {
        return lines.stream()
                .filter(line -> line.direction() == direction)
                .map(CaptureLine::total)
                .reduce(BigDecimal.ZERO, BigDecimal::add);
    }
}
