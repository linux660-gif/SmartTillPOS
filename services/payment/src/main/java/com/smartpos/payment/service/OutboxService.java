package com.smartpos.payment.service;

import com.smartpos.payment.domain.OutboxEvent;
import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.repository.OutboxEventRepository;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.time.Clock;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Writes domain events (README: payment.captured, payment.refunded) into the outbox.
 * Called inside the same transaction as the payment change, so the event exists if and only if the change does.
 */
@Service
public class OutboxService {

    private final OutboxEventRepository events;
    private final ObjectMapper objectMapper;
    private final Clock clock;

    public OutboxService(OutboxEventRepository events, ObjectMapper objectMapper, Clock clock) {
        this.events = events;
        this.objectMapper = objectMapper;
        this.clock = clock;
    }

    public void record(Payment payment, String eventType, Map<String, Object> extra) {
        Map<String, Object> event = new LinkedHashMap<>();
        event.put("event_id", UUID.randomUUID().toString());
        event.put("event_type", eventType);
        event.put("occurred_at", clock.instant().toString());
        event.put("correlation_id", payment.getCorrelationId());
        event.put("payment_id", payment.getId().toString());
        event.put("direction", payment.getDirection().name());
        event.put("reference_type", payment.getReferenceType().name());
        event.put("reference_id", payment.getReferenceId().toString());
        event.put("currency", payment.getCurrency());
        event.put("total_amount", payment.getTotalAmount().toPlainString());
        event.put("refunded_amount", payment.getRefundedAmount().toPlainString());
        event.put("status", payment.getStatus().name());
        event.put("splits", splitSummary(payment.getSplits()));
        event.putAll(extra);

        String payload = objectMapper.writeValueAsString(event);
        events.save(new OutboxEvent(UUID.randomUUID(), payment.getId(), eventType, payload, clock.instant()));
    }

    private static List<Map<String, String>> splitSummary(List<PaymentSplit> splits) {
        return splits.stream()
                .map(split -> Map.of(
                        "method", split.getMethod().name(),
                        "status", split.getStatus().name(),
                        "amount", split.getAmount().toPlainString()))
                .toList();
    }
}
