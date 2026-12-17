package com.smartpos.payment.exception;

import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;

/** A business-rule failure that maps to an HTTP status and an error code. */
public class ApiException extends RuntimeException {

    private final HttpStatusCode status;
    private final String code;
    private final transient Object details;

    public ApiException(HttpStatusCode status, String code, String message, Object details) {
        super(message);
        this.status = status;
        this.code = code;
        this.details = details;
    }

    public static ApiException badRequest(String code, String message) {
        return new ApiException(HttpStatus.BAD_REQUEST, code, message, null);
    }

    /** 422: the request is well formed but breaks a payment rule (for example splits that do not add up). */
    public static ApiException unprocessable(String code, String message) {
        return new ApiException(HttpStatusCode.valueOf(422), code, message, null);
    }

    public static ApiException notFound(String message) {
        return new ApiException(HttpStatus.NOT_FOUND, "NOT_FOUND", message, null);
    }

    public static ApiException conflict(String code, String message) {
        return new ApiException(HttpStatus.CONFLICT, code, message, null);
    }

    public static ApiException forbidden(String message) {
        return new ApiException(HttpStatus.FORBIDDEN, "FORBIDDEN", message, null);
    }

    public HttpStatusCode getStatus() {
        return status;
    }

    public String getCode() {
        return code;
    }

    public Object getDetails() {
        return details;
    }
}
