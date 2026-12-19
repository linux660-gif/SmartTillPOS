# API Gateway

FastAPI gateway for SmartTillPOS. It is the only exposed port (8000). Clients call `/api/v1/{service}/<path>`, and the gateway checks the JWT, applies the permission in the route table, adds trusted identity headers and forwards the request to the service.

## Run

```bash
cd gateway
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env          # adjust the values
.venv/bin/uvicorn app.main:create_app --factory --port 8000
```

The README targets Python 3.13. The suite was run on Python 3.14 in the development environment.

## Test

```bash
.venv/bin/pytest
```

The tests run the real app against fake upstream services (`httpx.MockTransport`), so they need no running services. They cover routing, JWT rules, identity-header handling, permissions, retries, timeouts, circuit breakers, rate limits, body limits, CORS, aggregation, the merged OpenAPI document and metrics.

## Endpoints

| Path | Auth | Purpose |
|---|---|---|
| `/api/v1/{service}/**` | per route | Forwards to the service (see `config/routes.yaml`) |
| `/api/v1/pos/bootstrap` | any valid token | Store settings, current shift and till config in one call |
| `/api/v1/dashboard` | `report.view` | Sales today, stock valuation, open alerts |
| `/health` | none | Liveness |
| `/ready` | none | 200 only when every upstream answers its health path |
| `/metrics` | none | Prometheus metrics. Keep it off the public network |
| `/docs` | none | Swagger UI over the merged OpenAPI document |
| `/openapi.json` | none | Merged spec from every service that exposes one |

Errors use one envelope: `{"error": {"code", "message", "request_id", "details"}}`.

## Route table

`config/routes.yaml` lists the services, their URLs and timeouts, and one rule per endpoint.

- Each rule sets exactly one of `public`, `authenticated`, `permission`, or `internal`.
- Rules are checked in order and the first match wins. An `internal` rule answers 404 for its paths wherever it sits.
- A path with no rule answers 404, so a new endpoint is reachable only once it has a row. Services still apply fine-grained checks.
- `rate_limit: login` applies the stricter per-IP login bucket.

The M-Pesa callback is `public`, because Safaricom calls it. Payment checks the token in the path.

## Authentication

- Tokens must be RS256 and carry `iss`, `aud`, `sub`, `iat` and `exp`. Clock leeway is 10 seconds.
- Keys come from the Employees JWKS (`GATEWAY_JWKS_URL`), cached for 10 minutes. An unknown `kid` triggers a refresh, at most once every 30 seconds.
- Claims used: `sub` (user id), `role`, `permissions` (list of codes), and optional `till_id`.
- `GATEWAY_JWT_PUBLIC_KEY_PEM` is a static key for local development only.

## Headers sent to services

The gateway sends `X-Request-Id` (always new), `X-User-Id`, `X-User-Role` and `X-Till-Id` from the token. It forwards only `Accept`, `Accept-Language`, `Content-Type`, `Idempotency-Key`, `If-None-Match` and `If-Modified-Since` from the client. Client copies of identity headers and `Authorization` are dropped.

## Resilience

| Concern | Behaviour |
|---|---|
| Timeouts | 5 s by default; payment 30 s; checkout 30 s. Connect timeout 2 s |
| Retries | GET only, two retries with backoff, on timeouts, connection errors, 502, 503 and 504 |
| Circuit breaker | One per service. Opens after 5 failures in a row, fails fast with 503 for 30 s, then allows one probe |
| Rate limits | Token buckets per user, per IP and for login. Exceeding one returns 429 with `Retry-After` |
| Body size | 1 MiB by default. Larger bodies return 413 before anything is forwarded |

## Configuration

Settings come from `GATEWAY_*` environment variables or `.env`. See `.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `GATEWAY_ENVIRONMENT` | `dev` | `prod` requires `GATEWAY_JWKS_URL` and no `*` in CORS |
| `GATEWAY_JWKS_URL` | none | Employees JWKS endpoint |
| `GATEWAY_JWT_PUBLIC_KEY_PEM` | none | Static PEM fallback. `\n` is accepted for newlines |
| `GATEWAY_CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list |
| `GATEWAY_RATE_LIMIT_PER_USER` / `_PER_IP` / `_LOGIN_PER_IP` | 300 / 600 / 10 | Requests per minute |
| `GATEWAY_SERVICE_<NAME>_URL` | from `routes.yaml` | Upstream base URL |

## Limitations

- Rate limits, circuit breakers and the JWKS cache live in memory. Each replica keeps its own state. Use Redis before running more than one replica.
- Responses are buffered, not streamed. Large exports from Reports pass through the gateway in full.
- The aggregation source paths (`dashboard` and `bootstrap` in `routes.yaml`) are assumptions. Check them against the Inventory and Reports APIs.
- Employees must publish `/.well-known/jwks.json` and seed the permission codes used in `routes.yaml`. Services must be reachable only from the gateway, because they trust its headers.
- `X-Forwarded-For` is ignored unless `GATEWAY_TRUST_FORWARDED_FOR=true`. Enable that only behind a proxy that sets it.
