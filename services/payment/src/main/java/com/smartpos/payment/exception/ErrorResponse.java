package com.smartpos.payment.exception;

import com.fasterxml.jackson.annotation.JsonProperty;

/** Error envelope shared with the API gateway: {@code { "error": { code, message, request_id, details } }}. */
public record ErrorResponse(Error error) {

    public record Error(
            String code,
            String message,
            @JsonProperty("request_id") String requestId,
            Object details
    ) {
    }
}
