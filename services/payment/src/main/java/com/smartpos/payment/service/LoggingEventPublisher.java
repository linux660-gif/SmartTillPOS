package com.smartpos.payment.service;

import com.smartpos.payment.domain.OutboxEvent;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/** Default publisher until RabbitMQ is wired in: events are written to the log and marked published. */
@Component
public class LoggingEventPublisher implements EventPublisher {

    private static final Logger log = LoggerFactory.getLogger(LoggingEventPublisher.class);

    @Override
    public void publish(OutboxEvent event) {
        log.info("event {} payment={} payload={}", event.getEventType(), event.getAggregateId(), event.getPayload());
    }
}
