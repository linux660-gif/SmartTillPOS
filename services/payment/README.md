# Payment service

Spring Boot 4 service (Java 21) that takes and refunds money at the till and pays suppliers. It listens on port 8105 and sits behind the API gateway, which is the only path clients use.

## What it does

- Tenders: cash (with change), card through Stripe, M-Pesa STK push (Daraja), and PayPal Orders v2.
- Split payments: one sale can use several tenders. Each split is captured and refunded separately.
- Refunds per split, and supplier payouts (direction `OUT`, managers only).
- A reconciliation report for a date range.
- A transactional outbox writes `payment.captured` and `payment.refunded`. The RabbitMQ publisher is not wired yet, so events are only logged.

## Endpoints

The gateway prefixes each path with `/api/v1/payment`. The permission is the one the gateway checks first.

| Method and path | Permission | Notes |
|---|---|---|
| `POST /payments` | `payment.capture` | Create and process a payment. Returns 201, 200 on replay, 402 when declined |
| `GET /payments/{id}` | `payment.capture` | Status of one payment, with its splits |
| `GET /payments?referenceType=&referenceId=` | `payment.capture` | Payments for a sale or supplier invoice |
| `POST /payments/{id}/cancel` | `payment.capture` | Cancels a pending payment only |
| `POST /payments/paypal/orders/{orderId}/capture` | `payment.capture` | Captures after the buyer approves. 402 when declined |
| `GET /payments/{id}/refunds` | `payment.capture` | Refunds for a payment |
| `POST /payments/{id}/refunds` | `refund.create` (service also requires ADMIN or MANAGER) | Refund a split or the whole payment |
| `GET /payments/reconciliation?from=&to=` | `report.view` (ADMIN or MANAGER) | At most 366 days |
| `POST /payments/mpesa/callback/{token}` | public | Called by Safaricom. The token in the path is the only check |

Send `Idempotency-Key` (at most 128 characters) on `POST /payments`. A replay returns the stored result with `Idempotent-Replayed: true`. Reusing a key with a different body returns 409.

Errors use the shared envelope `{"error": {"code", "message", "request_id", "details"}}`. Codes you will meet include `SPLITS_DO_NOT_MATCH_TOTAL`, `ONE_CUSTOMER_APPROVAL_PER_PAYMENT` and `METHOD_NOT_FOR_DIRECTION` (422), `IDEMPOTENCY_KEY_REUSED` (409), `PAYMENT_DECLINED` (402), `PROVIDER_ERROR` (502 on a failed refund) and `VALIDATION_ERROR` (400).

## Payment rules

- Each payment has at most one asynchronous split (M-Pesa or PayPal). Synchronous splits (cash, card) run first.
- If a later split fails, the captured synchronous splits are reversed through their own provider. Money that cannot be reversed is marked `NEEDS_REVIEW`.
- A late M-Pesa success, or one whose amount differs from the request, is marked `NEEDS_REVIEW`.
- Pending payments expire after `payment.pending-timeout` (default 5 minutes) and are cancelled by a scheduled job.
- M-Pesa refunds are not automated. They are recorded as `MANUAL_REQUIRED`.
- Card tokens must start with `pm_`. M-Pesa amounts must be whole shillings and the phone number must match `254[17]XXXXXXXX`.

## Configuration

Spring reads these from the environment. Export them in your shell or your run tool. Spring does not read `.env` by itself.

| Variable | Default | Meaning |
|---|---|---|
| `PAYMENT_PORT` | `8105` | HTTP port |
| `PAYMENT_DB_URL`, `PAYMENT_DB_USER`, `PAYMENT_DB_PASSWORD` | H2 file in `./data` | Database. Required in the `prod` profile |
| `PAYMENT_DB_SCHEMA` | `payment` | Schema for Flyway and Hibernate in the `prod` profile |
| `MPESA_ENABLED`, `MPESA_BASE_URL`, `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY` | disabled, sandbox | Daraja settings |
| `MPESA_CALLBACK_URL`, `MPESA_CALLBACK_TOKEN` | gateway route, empty | Callback base URL and the secret path token. An empty token rejects every callback |
| `STRIPE_ENABLED`, `STRIPE_BASE_URL`, `STRIPE_SECRET_KEY` | disabled | Stripe settings |
| `PAYPAL_ENABLED`, `PAYPAL_BASE_URL`, `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, `PAYPAL_RETURN_URL`, `PAYPAL_CANCEL_URL` | disabled, sandbox | PayPal settings |

See `.env.example` for a template.

## Running and testing

```bash
cd services/payment
./mvnw spring-boot:run       # development: H2 file database under ./data
./mvnw test                  # unit and end-to-end tests
```

Production uses the `prod` profile with PostgreSQL: `SPRING_PROFILES_ACTIVE=prod`.

The tests use an in-memory H2 database. Provider HTTP calls go to a `MockRestServiceServer`, so no test calls a real provider. `PaymentFlowTest` covers the full flows through MockMvc, `PaymentExpiryTest` covers expiry, `MpesaServiceTest` covers the Daraja request and callback parsing, and `PaymentApplicationTests` checks that the context starts.

## Limitations

- Stripe, PayPal and M-Pesa are verified only against mocked endpoints. Test them in each provider's sandbox before relying on them.
- M-Pesa callbacks need a public HTTPS address. Safaricom IP allowlisting is not implemented, so the callback token is the only check.
- No RabbitMQ publisher yet; outbox events are only logged.
- The development database is H2, not SQLite as the root README suggests.
- Permission codes such as `payment.capture` must be seeded by Employees.
- The service trusts `X-User-*` headers from the gateway, so it must be reachable only through the gateway.
