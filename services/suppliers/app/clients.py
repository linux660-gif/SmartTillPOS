from decimal import Decimal
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, ValidationError

from .config import setting
from .errors import ServiceError
from .models import PaymentStatus


def service_url(name: str) -> str:
    value = setting(name)
    try:
        url = httpx.URL(value)
    except httpx.InvalidURL:
        raise RuntimeError(f"Invalid {name}") from None
    if url.scheme not in {"http", "https"} or not url.host or url.query or url.fragment:
        raise RuntimeError(f"Invalid {name}")
    return value.rstrip("/")


class PayoutResult(BaseModel):
    payment_id: str = Field(min_length=1, max_length=160, pattern=r"^\S+$")
    status: PaymentStatus
    amount: Decimal | None = None
    direction: Literal["OUT"] | None = None
    supplier_payment_id: UUID | None = None


class UpstreamRejectedError(ServiceError):
    def __init__(self, service: str):
        super().__init__(422, "UPSTREAM_REJECTED", f"{service} rejected the request.")


class Upstreams:
    def __init__(self, http: httpx.Client):
        self.http = http
        self.inventory = service_url("INVENTORY_URL")
        self.payment = service_url("PAYMENT_URL")

    def _post(
        self, service: str, url: str, payload: dict, key: UUID, request_id: str, timeout: float
    ):
        headers = {"Idempotency-Key": str(key), "X-Request-Id": request_id}
        try:
            response = self.http.post(url, json=payload, headers=headers, timeout=timeout)
        except httpx.HTTPError as exc:
            raise ServiceError(
                503, "UPSTREAM_UNAVAILABLE", f"{service} unavailable. Retry with the same key."
            ) from exc
        if response.status_code in (400, 404, 422):
            raise UpstreamRejectedError(service)
        if not response.is_success:
            raise ServiceError(
                502, "UPSTREAM_ERROR", f"{service} did not confirm. Retry with the same key."
            )
        return response

    def receive(self, payload: dict, receipt_id: UUID, request_id: str) -> None:
        response = self._post(
            "Inventory", f"{self.inventory}/stock/receive", payload, receipt_id, request_id, 4
        )
        if response.status_code not in (200, 201, 204):
            raise ServiceError(
                502, "RECEIPT_UNCONFIRMED", "Inventory has not confirmed the receipt."
            )

    def pay(self, payload: dict, payout_id: UUID, request_id: str) -> PayoutResult:
        response = self._post(
            "Payment", f"{self.payment}/payments", payload, payout_id, request_id, 25
        )
        try:
            result = PayoutResult.model_validate_json(response.content)
        except ValidationError as exc:
            raise ServiceError(
                502, "INVALID_PAYMENT_RESPONSE", "Payment returned an invalid response."
            ) from exc
        if (result.amount is not None and result.amount != Decimal(payload["amount"])) or (
            result.supplier_payment_id is not None and result.supplier_payment_id != payout_id
        ):
            raise ServiceError(
                502, "PAYMENT_MISMATCH", "Payment confirmation does not match the request."
            )
        return result
