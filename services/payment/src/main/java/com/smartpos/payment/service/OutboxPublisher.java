package com.smartpos.payment.service;

import com.smartpos.payment.domain.OutboxEvent;
import com.smartpos.payment.repository.OutboxEventRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;

/** Publishes unpublished outbox rows in the order they were written. Stops at the first failure to keep ordering. */
@Component
@ConditionalOnProperty(prefix = "payment.outbox", name = "enabled", havingValue = "true", matchIfMissing = true)
public class OutboxPublisher {

    private static final Logger log = LoggerFactory.getLogger(OutboxPublisher.class);

    private final OutboxEventRepository events;
    private final EventPublisher publisher;
    private final Clock clock;

    public OutboxPublisher(OutboxEventRepository events, EventPublisher publisher, Clock clock) {
        this.events = events;
        this.publisher = publisher;
        this.clock = clock;
    }

    @Scheduled(fixedDelayString = "${payment.outbox.poll-interval-ms:5000}")
    @Transactional
    public int publishPending() {
        int published = 0;
        for (OutboxEvent event : events.findTop100ByPublishedAtIsNullOrderByCreatedAtAsc()) {
            try {
                publisher.publish(event);
                event.markPublished(clock.instant());
                published++;
            } catch (RuntimeException ex) {
                log.warn("Outbox event {} could not be published; will retry", event.getId(), ex);
                break;
            }
        }
        return published;
    }
}
