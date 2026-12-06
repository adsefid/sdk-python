from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from .._serialization import format_datetime, opt_datetime, opt_str, req_int, req_list, req_str
from ..enums import (
    WebServiceMessageStatus,
    WebServiceResponseCode,
    parse_message_status,
    parse_response_code,
)

TemplateParameterValue = str | int | float | Decimal
"""A value bound to one named template parameter.

The API accepts a JSON string or a JSON number for any parameter. For a
parameter the template declares as ``number``, the service substitutes a
numeric *string* verbatim, so pass a string whenever the exact digits matter:
``"001234"`` keeps its leading zeros and ``"1.50"`` keeps its trailing zero,
where the numbers ``1234`` and ``1.5`` would not.

A `Decimal` is serialized as a numeric string for the same reason — that is the
only representation that survives the round trip exactly. Plain `int` and
`float` travel as JSON numbers.
"""


def serialize_template_parameters(
    parameters: dict[str, TemplateParameterValue],
) -> dict[str, str | int | float]:
    """Render a template parameter map into JSON-encodable values.

    `Decimal` becomes its exact decimal string rather than a lossy float.
    """
    return {
        name: str(value) if isinstance(value, Decimal) else value
        for name, value in parameters.items()
    }


@dataclass(frozen=True, slots=True)
class CancelledMessageItem:
    """A cancellation outcome, including per-identifier errors for unmatched IDs."""

    message_id: str | None
    local_id: str | None
    status: WebServiceMessageStatus | None
    raw_status: int

    @property
    def error_code(self) -> WebServiceResponseCode | None:
        """Return the named error for an unmatched ID, or None for a message status."""
        code, _ = parse_response_code(self.raw_status)
        return code

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "local_id": self.local_id,
            "status": self.raw_status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CancelledMessageItem:
        status, raw_status = parse_message_status(req_int(data, "status"))
        return cls(
            message_id=opt_str(data, "message_id"),
            local_id=opt_str(data, "local_id"),
            status=status,
            raw_status=raw_status,
        )


@dataclass(frozen=True, slots=True)
class CancelResponse:
    cancelled_messages: list[CancelledMessageItem]
    failed_to_cancel: list[CancelledMessageItem]

    def to_dict(self) -> dict[str, Any]:
        return {
            "cancelled_messages": [item.to_dict() for item in self.cancelled_messages],
            "failed_to_cancel": [item.to_dict() for item in self.failed_to_cancel],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CancelResponse:
        return cls(
            cancelled_messages=[
                CancelledMessageItem.from_dict(item)
                for item in req_list(data, "cancelled_messages")
            ],
            failed_to_cancel=[
                CancelledMessageItem.from_dict(item) for item in req_list(data, "failed_to_cancel")
            ],
        )


@dataclass(frozen=True, slots=True)
class StatusReceptor:
    message_id: str
    local_id: str | None
    status: WebServiceMessageStatus | None
    raw_status: int
    receptor: str
    send_time: datetime | None
    delivery_time: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "local_id": self.local_id,
            "status": self.raw_status,
            "receptor": self.receptor,
            "send_time": format_datetime(self.send_time),
            "delivery_time": format_datetime(self.delivery_time),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StatusReceptor:
        status, raw_status = parse_message_status(req_int(data, "status"))
        return cls(
            message_id=req_str(data, "message_id"),
            local_id=opt_str(data, "local_id"),
            status=status,
            raw_status=raw_status,
            receptor=req_str(data, "receptor"),
            send_time=opt_datetime(data, "send_time"),
            delivery_time=opt_datetime(data, "delivery_time"),
        )


@dataclass(frozen=True, slots=True)
class StatusResponse:
    receptors: list[StatusReceptor]

    def to_dict(self) -> dict[str, Any]:
        return {"receptors": [item.to_dict() for item in self.receptors]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StatusResponse:
        return cls(
            receptors=[StatusReceptor.from_dict(item) for item in req_list(data, "receptors")]
        )
