import logging
from contextlib import asynccontextmanager
from uuid import uuid4
import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException

from .api import router
from .clients import Upstreams
from .database import database_url, make_engine
from .errors import ServiceError
from .models import Supplier


def error_response(request: Request, status: int, code: str, message: str, details=None):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request.state.request_id,
                "details": details,
            }
        },
    )


def create_app(
    db_url: str | None = None, *, transport: httpx.BaseTransport | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # HTTPX includes the complete upstream request URL in its INFO logs.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        engine = make_engine(db_url or database_url())
        app.state.engine = engine
        try:
            with httpx.Client(transport=transport, trust_env=False) as http:
                app.state.upstreams = Upstreams(http)
                yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Suppliers Service",
        description="Suppliers, purchase orders, goods receipts, invoices and payment requests.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.include_router(router)

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        incoming = request.headers.get("X-Request-Id", "")
        request.state.request_id = (
            incoming
            if incoming.isascii() and incoming.isprintable() and 0 < len(incoming) <= 128
            else str(uuid4())
        )
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(ServiceError)
    async def service_error(request, exc):
        return error_response(request, exc.status, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        details = [{"field": err["loc"], "message": err["msg"]} for err in exc.errors()]
        return error_response(request, 422, "VALIDATION_ERROR", "Invalid request.", details)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error_response(request, exc.status_code, "HTTP_ERROR", exc.detail)

    @app.exception_handler(IntegrityError)
    async def constraint_error(request, _exc):
        return error_response(request, 409, "CONFLICT", "Duplicate or conflicting record.")

    @app.exception_handler(OperationalError)
    async def database_error(request, _exc):
        return error_response(
            request, 503, "DATABASE_UNAVAILABLE", "Supplier database unavailable."
        )

    @app.get("/")
    def home():
        return {
            "message": "Welcome to the Suppliers Service",
            "service": "Suppliers Service",
            "status": "running",
        }

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        try:
            with app.state.engine.connect() as conn:
                conn.execute(select(Supplier.id).limit(1))
        except SQLAlchemyError as exc:
            raise ServiceError(
                503, "DATABASE_UNAVAILABLE", "Supplier database is not ready."
            ) from exc
        return {"status": "ready"}

    return app


app = create_app()
