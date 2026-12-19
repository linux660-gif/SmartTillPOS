-- Payment service schema (PostgreSQL in production, H2 in PostgreSQL mode for local dev and tests).
-- Cross-service references (sale, supplier invoice, employee, till) are plain IDs with no foreign keys.

CREATE TABLE payments (
    id               UUID          NOT NULL PRIMARY KEY,
    direction        VARCHAR(8)    NOT NULL,              -- IN (customer pays) or OUT (supplier payout)
    status           VARCHAR(24)   NOT NULL,              -- PENDING, CAPTURED, FAILED, CANCELLED, PARTIALLY_REFUNDED, REFUNDED
    reference_type   VARCHAR(32)   NOT NULL,              -- SALE or SUPPLIER_INVOICE
    reference_id     UUID          NOT NULL,
    currency         VARCHAR(3)    NOT NULL,
    total_amount     NUMERIC(19,2) NOT NULL,
    refunded_amount  NUMERIC(19,2) NOT NULL DEFAULT 0,
    till_id          VARCHAR(64),
    created_by       VARCHAR(64)   NOT NULL,
    idempotency_key  VARCHAR(128),
    request_hash     VARCHAR(64)   NOT NULL,
    correlation_id   VARCHAR(64),
    failure_reason   VARCHAR(500),
    version          BIGINT        NOT NULL DEFAULT 0,
    created_at       TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at       TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at     TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uk_payments_idempotency_key UNIQUE (idempotency_key)
);

CREATE INDEX idx_payments_reference     ON payments (reference_type, reference_id);
CREATE INDEX idx_payments_status_created ON payments (status, created_at);

CREATE TABLE payment_splits (
    id                         UUID          NOT NULL PRIMARY KEY,
    payment_id                 UUID          NOT NULL REFERENCES payments (id),
    sequence_no                INT           NOT NULL,
    method                     VARCHAR(16)   NOT NULL,   -- CASH, CARD, MPESA, PAYPAL
    status                     VARCHAR(16)   NOT NULL,   -- PENDING, CAPTURED, FAILED, CANCELLED, REVERSED, NEEDS_REVIEW
    amount                     NUMERIC(19,2) NOT NULL,
    tendered_amount            NUMERIC(19,2),
    change_amount              NUMERIC(19,2),
    refunded_amount            NUMERIC(19,2) NOT NULL DEFAULT 0,
    customer_phone             VARCHAR(16),
    provider_reference         VARCHAR(128),            -- M-Pesa CheckoutRequestID, Stripe PaymentIntent id, PayPal order id
    provider_capture_reference VARCHAR(128),            -- PayPal capture id (needed for refunds)
    provider_receipt           VARCHAR(64),             -- M-Pesa receipt number
    redirect_url               VARCHAR(1000),           -- PayPal approval link for the buyer
    failure_reason             VARCHAR(500),
    created_at                 TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at                 TIMESTAMP WITH TIME ZONE NOT NULL,
    captured_at                TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uk_split_payment_sequence UNIQUE (payment_id, sequence_no),
    CONSTRAINT uk_split_provider_reference UNIQUE (provider_reference)
);

CREATE INDEX idx_splits_status_method ON payment_splits (status, method);

CREATE TABLE refunds (
    id                 UUID          NOT NULL PRIMARY KEY,
    payment_id         UUID          NOT NULL REFERENCES payments (id),
    split_id           UUID          NOT NULL REFERENCES payment_splits (id),
    amount             NUMERIC(19,2) NOT NULL,
    reason             VARCHAR(255)  NOT NULL,
    status             VARCHAR(24)   NOT NULL,            -- COMPLETED or MANUAL_REQUIRED
    provider_reference VARCHAR(128),
    created_by         VARCHAR(64)   NOT NULL,
    created_at         TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE INDEX idx_refunds_payment ON refunds (payment_id);

-- Transactional outbox: rows are written in the same transaction as the state change and published later.
CREATE TABLE outbox_events (
    id            UUID          NOT NULL PRIMARY KEY,
    aggregate_id  UUID          NOT NULL,
    event_type    VARCHAR(64)   NOT NULL,
    payload       VARCHAR(8000) NOT NULL,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL,
    published_at  TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_outbox_unpublished ON outbox_events (published_at, created_at);
