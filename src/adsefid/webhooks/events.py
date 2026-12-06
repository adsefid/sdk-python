from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from .._serialization import (
    _opt_datetime,
    _opt_str,
    _req_datetime,
    _req_int,
    _req_items,
    _req_str,
)
from ..enums import WebServiceMessageStatus, parse_message_status


@dataclass(frozen=True, slots=True)
class ReceiveWebhookItem:
    id: int
    line_number: str
    sender: str
    message: str
    receive_date: datetime | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReceiveWebhookItem:
        return cls(
            id=_req_int(data, "id"),
            line_number=_req_str(data, "line_number"),
            sender=_req_str(data, "sender"),
            message=_req_str(data, "message"),
            receive_date=_opt_datetime(data, "receive_date"),
        )


@dataclass(frozen=True, slots=True)
class ReceiveWebhookEvent:
    id: str
    type: Literal["receive"]
    occurred_at: datetime
    attempt: int
    version: str
    data: list[ReceiveWebhookItem]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ReceiveWebhookEvent:
        return cls(
            id=_req_str(payload, "id"),
            type="receive",
            occurred_at=_req_datetime(payload, "occurred_at"),
            attempt=_req_int(payload, "attempt"),
            version=_req_str(payload, "version"),
            data=_req_items(payload, "data", ReceiveWebhookItem.from_dict),
        )


@dataclass(frozen=True, slots=True)
class StatusWebhookItem:
    id: str
    local_id: str | None
    status_delivery: WebServiceMessageStatus | None
    raw_status_delivery: int
    delivery_time: datetime | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StatusWebhookItem:
        status_delivery, raw_status_delivery = parse_message_status(
            _req_int(data, "status_delivery")
        )
        return cls(
            id=_req_str(data, "id"),
            local_id=_opt_str(data, "local_id"),
            status_delivery=status_delivery,
            raw_status_delivery=raw_status_delivery,
            delivery_time=_opt_datetime(data, "delivery_time"),
        )


@dataclass(frozen=True, slots=True)
class StatusWebhookEvent:
    id: str
    type: Literal["status"]
    occurred_at: datetime
    attempt: int
    version: str
    data: list[StatusWebhookItem]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> StatusWebhookEvent:
        return cls(
            id=_req_str(payload, "id"),
            type="status",
            occurred_at=_req_datetime(payload, "occurred_at"),
            attempt=_req_int(payload, "attempt"),
            version=_req_str(payload, "version"),
            data=_req_items(payload, "data", StatusWebhookItem.from_dict),
        )


@dataclass(frozen=True, slots=True)
class MessengerStatusWebhookEvent:
    id: str
    type: Literal["messenger.status"]
    occurred_at: datetime
    attempt: int
    version: str
    data: list[StatusWebhookItem]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> MessengerStatusWebhookEvent:
        return cls(
            id=_req_str(payload, "id"),
            type="messenger.status",
            occurred_at=_req_datetime(payload, "occurred_at"),
            attempt=_req_int(payload, "attempt"),
            version=_req_str(payload, "version"),
            data=_req_items(payload, "data", StatusWebhookItem.from_dict),
        )


WebhookEvent = ReceiveWebhookEvent | StatusWebhookEvent | MessengerStatusWebhookEvent
