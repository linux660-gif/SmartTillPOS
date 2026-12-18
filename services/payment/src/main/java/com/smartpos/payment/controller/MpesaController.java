package com.smartpos.payment.controller;

import com.smartpos.payment.config.PaymentProperties;
import com.smartpos.payment.dto.MpesaCallbackEnvelope;
import com.smartpos.payment.exception.ApiException;
import com.smartpos.payment.service.MpesaService;
import com.smartpos.payment.service.PaymentService;
import io.swagger.v3.oas.annotations.Hidden;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;


@RestController
@RequestMapping("/payments/mpesa")
@Hidden
public class MpesaController {

    private final MpesaService mpesa;
    private final PaymentService payments;
    private final String expectedToken;

    public MpesaController(MpesaService mpesa, PaymentService payments, PaymentProperties properties) {
        this.mpesa = mpesa;
        this.payments = payments;
        this.expectedToken = properties.getMpesa().getCallbackToken();
    }

    @PostMapping("/callback/{token}")
    public Map<String, Object> callback(@PathVariable String token, @RequestBody MpesaCallbackEnvelope body) {
        if (!tokenMatches(token)) {
            throw ApiException.notFound("Not found");
        }
        MpesaService.CallbackResult result = mpesa.parseCallback(body);
        payments.applyMpesaResult(result);
        return Map.of("ResultCode", 0, "ResultDesc", "Accepted");
    }

    private boolean tokenMatches(String token) {
        if (expectedToken == null || expectedToken.isBlank() || token == null) {
            return false;
        }
        return MessageDigest.isEqual(token.getBytes(StandardCharsets.UTF_8), expectedToken.getBytes(StandardCharsets.UTF_8));
    }
}
