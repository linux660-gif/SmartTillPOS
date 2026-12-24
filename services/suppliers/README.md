# Suppliers Service

FastAPI on port 8104. This service owns the supplier catalogue, purchase orders, goods receipts, invoices, payment requests and statements. It keeps its own database and references employees and Inventory products by UUID.

## Run locally

From the repository root in PowerShell with Python 3.13 installed, run

```powershell
Set-Location services/suppliers
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8104
```

Use [Swagger UI](http://127.0.0.1:8104/docs) for request schemas and examples. The original welcome endpoint, `/health` and `/ready` are public. Readiness checks the supplier database. The API starts independently of RabbitMQ, Inventory and Payment. Accepted stock needs confirmation from Inventory and a payout needs confirmation from Payment.

The gateway must strip client identity headers, authenticate the user and supply `X-User-Id` (UUID) and `X-User-Role`. Keep this API private since it trusts those headers. An optional `X-Request-Id` is echoed in responses and included in error bodies.

| Role | Access |
| --- | --- |
| `ADMIN`, `MANAGER` | All supplier, order, receiving and accounting operations |
| `STOCK_CLERK` | Read suppliers and orders, view and record receipts |
| Other roles | No business endpoints |

For a local example, run in another PowerShell window

```powershell
$base = 'http://127.0.0.1:8104'
$headers = @{ 'X-User-Id' = [guid]::NewGuid().ToString(); 'X-User-Role' = 'MANAGER' }
$supplier = Invoke-RestMethod -Uri "$base/suppliers" -Headers $headers -Method Post -ContentType 'application/json' -Body '{"name":"Green Valley","payment_terms_days":30}'
Invoke-RestMethod -Uri "$base/suppliers/$($supplier.id)" -Headers $headers
```

## Procurement workflow

1. Create a supplier with `POST /suppliers`. Include optional `contacts` and `products`. Sending either array in `PATCH /suppliers/{id}` replaces that collection. Set `status` to `INACTIVE` to stop new orders. Use `GET /suppliers?q=valley` or filter by `product_id` or `status`.
2. Create a draft with `POST /purchase-orders`. Supply `supplier_id`, optional `expected_date` and `items` with `product_id`, `qty_ordered` and `unit_cost`. Costs are positive decimal amounts with up to two fractional digits. A manager can replace a draft with `PUT /purchase-orders/{id}`.
3. POST to `/purchase-orders/{id}/submit` and then `/approve` or `/reject`. Rejection returns the order to draft. A draft or approved order can be cancelled with `/cancel` before invoicing or receiving.
4. POST to `/purchase-orders/{id}/receipts` with optional `location_id`, `note` and an `items` array. Each item uses the order line's `po_item_id`, accepted `qty_received` and optional `qty_rejected`. Rejected units remain outstanding. Read the order or its receipt history with GET.
5. POST to `/invoices` with `po_id`, `invoice_no`, `amount` and optional `due_date`. The supplier comes from the order. The default due date adds the supplier's payment terms to today's UTC date. Invoice numbers are unique per supplier.
6. POST to `/invoices/{id}/pay` with `{"amount":"12.50"}` for an installment or `{}` for the full outstanding balance. Only captured amounts reduce the balance. A fully received order closes once all recorded invoices are paid. Check `GET /invoices/{id}` or `GET /suppliers/{id}/statement`.

Receipt and payment POSTs require an `Idempotency-Key` header. Generate a unique key per operation and keep it until the operation finishes. On a timeout, 502 or 503, retry the same payload and key as the same user. The pending record prevents a second operation against that order or invoice while the outcome is unknown. A confirmed rejection allows a corrected request with a new key. A 202 payout is pending settlement.

## Private configuration

The API, Alembic and the worker read `services/suppliers/.env` automatically. The example file contains local development values only. Keep credentials out of `.env.example`. Git and Docker builds using this directory as their context exclude the private file.

For production, inject the settings through the deployment environment or its secret manager. Environment variables take precedence over the local file. A missing or empty required value stops the affected process at startup. Restart the process after changing a value.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `SUPPLIERS_DATABASE_URL` | API, Alembic and worker | Database connection. Relative SQLite paths resolve inside this service. Use the `postgresql+psycopg` driver for PostgreSQL. |
| `INVENTORY_URL` | API | Inventory base URL |
| `PAYMENT_URL` | API | Payment base URL |
| `RABBITMQ_URL` | Worker | RabbitMQ connection |
| `RABBITMQ_EXCHANGE` | Worker | Durable topic exchange |

## External contracts

The REST adapters in `app/clients.py` assume these contracts. Both upstreams must deduplicate by the forwarded `Idempotency-Key`, which is the persisted local receipt or payout UUID.

- Inventory receives `POST /stock/receive` with `receipt_id`, `po_id`, `received_by`, `location_id` and `items` containing `product_id` and `qty`. A 200, 201 or 204 confirms the stock update.
- Payment receives `POST /payments` with `direction` set to `OUT`, `supplier_payment_id`, `supplier_id`, `invoice_id`, `amount` and `requested_by`. The response must contain a string `payment_id` and a `status` of `CAPTURED`, `PENDING` or `FAILED`.

To publish receipts and consume asynchronous settlements, run `.\.venv\Scripts\python.exe -m app.worker` separately. The worker publishes `po.received` from the transactional outbox. Bind a consumer queue to that key. Unroutable or unconfirmed events stay in the outbox. Consumers should deduplicate by `event_id`.

The worker binds `suppliers.payments` to `payment.captured` and `payment.failed`. It expects a version 1 JSON envelope with a UUID `event_id` and a `payload` containing `direction` set to `OUT`, `supplier_payment_id`, `payment_id` and `amount`. Duplicate confirmations leave the balance unchanged.

## Verify

From this directory, run

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app tests migrations
.\.venv\Scripts\ruff.exe format --check app tests migrations
```

The tests apply Alembic migrations to temporary SQLite databases, replace outgoing HTTP calls with a mock transport and exercise event processing without a live broker.
