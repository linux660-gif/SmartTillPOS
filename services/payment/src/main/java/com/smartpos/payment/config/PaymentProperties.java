package com.smartpos.payment.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

/** Settings bound from {@code payment.*} in application properties (env-driven in each profile). */
@ConfigurationProperties(prefix = "payment")
public class PaymentProperties {

    private String defaultCurrency = "KES";
    /** A payment still PENDING after this long is cancelled and its captured splits are reversed. */
    private Duration pendingTimeout = Duration.ofMinutes(5);
    private final Expiry expiry = new Expiry();
    private final Outbox outbox = new Outbox();
    private final Mpesa mpesa = new Mpesa();
    private final Stripe stripe = new Stripe();
    private final PayPal paypal = new PayPal();

    public String getDefaultCurrency() {
        return defaultCurrency;
    }

    public void setDefaultCurrency(String defaultCurrency) {
        this.defaultCurrency = defaultCurrency;
    }

    public Duration getPendingTimeout() {
        return pendingTimeout;
    }

    public void setPendingTimeout(Duration pendingTimeout) {
        this.pendingTimeout = pendingTimeout;
    }

    public Expiry getExpiry() {
        return expiry;
    }

    public Outbox getOutbox() {
        return outbox;
    }

    public Mpesa getMpesa() {
        return mpesa;
    }

    public Stripe getStripe() {
        return stripe;
    }

    public PayPal getPaypal() {
        return paypal;
    }

    public static class Expiry {
        private long intervalMs = 60_000;

        public long getIntervalMs() {
            return intervalMs;
        }

        public void setIntervalMs(long intervalMs) {
            this.intervalMs = intervalMs;
        }
    }

    public static class Outbox {
        private boolean enabled = true;
        private long pollIntervalMs = 5_000;

        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public long getPollIntervalMs() {
            return pollIntervalMs;
        }

        public void setPollIntervalMs(long pollIntervalMs) {
            this.pollIntervalMs = pollIntervalMs;
        }
    }

    public static class Mpesa {
        private boolean enabled;
        private String baseUrl = "https://sandbox.safaricom.co.ke";
        private String consumerKey = "";
        private String consumerSecret = "";
        private String shortcode = "174379";
        private String passkey = "";
        private String transactionType = "CustomerPayBillOnline";
        /** Public URL Safaricom calls back. The callback token is appended as the last path segment. */
        private String callbackUrl = "";
        private String callbackToken = "";

        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getBaseUrl() {
            return baseUrl;
        }

        public void setBaseUrl(String baseUrl) {
            this.baseUrl = baseUrl;
        }

        public String getConsumerKey() {
            return consumerKey;
        }

        public void setConsumerKey(String consumerKey) {
            this.consumerKey = consumerKey;
        }

        public String getConsumerSecret() {
            return consumerSecret;
        }

        public void setConsumerSecret(String consumerSecret) {
            this.consumerSecret = consumerSecret;
        }

        public String getShortcode() {
            return shortcode;
        }

        public void setShortcode(String shortcode) {
            this.shortcode = shortcode;
        }

        public String getPasskey() {
            return passkey;
        }

        public void setPasskey(String passkey) {
            this.passkey = passkey;
        }

        public String getTransactionType() {
            return transactionType;
        }

        public void setTransactionType(String transactionType) {
            this.transactionType = transactionType;
        }

        public String getCallbackUrl() {
            return callbackUrl;
        }

        public void setCallbackUrl(String callbackUrl) {
            this.callbackUrl = callbackUrl;
        }

        public String getCallbackToken() {
            return callbackToken;
        }

        public void setCallbackToken(String callbackToken) {
            this.callbackToken = callbackToken;
        }
    }

    public static class Stripe {
        private boolean enabled;
        private String baseUrl = "https://api.stripe.com";
        private String secretKey = "";

        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getBaseUrl() {
            return baseUrl;
        }

        public void setBaseUrl(String baseUrl) {
            this.baseUrl = baseUrl;
        }

        public String getSecretKey() {
            return secretKey;
        }

        public void setSecretKey(String secretKey) {
            this.secretKey = secretKey;
        }
    }

    public static class PayPal {
        private boolean enabled;
        private String baseUrl = "https://api-m.sandbox.paypal.com";
        private String clientId = "";
        private String clientSecret = "";
        private String returnUrl = "";
        private String cancelUrl = "";

        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getBaseUrl() {
            return baseUrl;
        }

        public void setBaseUrl(String baseUrl) {
            this.baseUrl = baseUrl;
        }

        public String getClientId() {
            return clientId;
        }

        public void setClientId(String clientId) {
            this.clientId = clientId;
        }

        public String getClientSecret() {
            return clientSecret;
        }

        public void setClientSecret(String clientSecret) {
            this.clientSecret = clientSecret;
        }

        public String getReturnUrl() {
            return returnUrl;
        }

        public void setReturnUrl(String returnUrl) {
            this.returnUrl = returnUrl;
        }

        public String getCancelUrl() {
            return cancelUrl;
        }

        public void setCancelUrl(String cancelUrl) {
            this.cancelUrl = cancelUrl;
        }
    }
}
