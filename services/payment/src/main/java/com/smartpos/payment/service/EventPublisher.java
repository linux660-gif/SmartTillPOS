package com.smartpos.payment.service;

import com.smartpos.payment.domain.OutboxEvent;

/** Where outbox events go. The RabbitMQ adapter (README event bus) implements this; until then see LoggingEventPublisher. */
public interface EventPublisher {

    /** Throws if the event could not be delivered, so the outbox row stays unpublished and is retried. */
    void publish(OutboxEvent event);
}
