package com.smartpos.payment.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/** Body that Safaricom posts to our callback URL after an STK push (Daraja "stkCallback" format). */
public record MpesaCallbackEnvelope(@JsonProperty("Body") Body body) {

    public record Body(@JsonProperty("stkCallback") StkCallback stkCallback) {
    }

    public record StkCallback(
            @JsonProperty("MerchantRequestID") String merchantRequestId,
            @JsonProperty("CheckoutRequestID") String checkoutRequestId,
            @JsonProperty("ResultCode") int resultCode,
            @JsonProperty("ResultDesc") String resultDesc,
            @JsonProperty("CallbackMetadata") CallbackMetadata callbackMetadata
    ) {
    }

    public record CallbackMetadata(@JsonProperty("Item") List<Item> items) {
    }

    public record Item(@JsonProperty("Name") String name, @JsonProperty("Value") Object value) {
    }
}
