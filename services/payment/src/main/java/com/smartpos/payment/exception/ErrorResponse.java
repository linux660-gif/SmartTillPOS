package com.smartpos.payment.exception;

import com.fasterxml.jackson.annotation.JsonProperty;


public record ErrorResponse(Error error) {

    public record Error(
            String code,
            String message,
            @JsonProperty("request_id") String requestId,
            Object details
    ) {
    }
}
