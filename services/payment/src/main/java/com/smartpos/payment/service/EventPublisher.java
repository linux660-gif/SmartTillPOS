package com.smartpos.payment.service;

import com.smartpos.payment.domain.OutboxEvent;


public interface EventPublisher {

  
    void publish(OutboxEvent event);
}
