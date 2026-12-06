from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .._serialization import _req_int, _req_items, _req_obj, _req_str
from ..enums import WebServiceResponseCode, parse_response_code


def _field_errors(data: dict[str, Any], key: str) -> dict[str, ApiFieldError]:
    raw = _req_obj(data, key)
    return {field: ApiFieldError.from_dict(_req_obj(raw, field)) for field in raw}


@dataclass(frozen=True, slots=True)
class ApiFieldError:
    """One field-level API error in an error envelope."""

    code: WebServiceResponseCode | int
    name: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": int(self.code), "name": self.name}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApiFieldError:
        code, raw_code = parse_response_code(_req_int(data, "code"))
        return cls(code=code if code is not None else raw_code, name=_req_str(data, "name"))


@dataclass(frozen=True, slots=True)
class ApiItemError:
    """Errors for one rejected item in a bulk or P2P request."""

    index: int
    errors: dict[str, ApiFieldError]

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "errors": {field: error.to_dict() for field, error in self.errors.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApiItemError:
        return cls(index=_req_int(data, "index"), errors=_field_errors(data, "errors"))


@dataclass(frozen=True, slots=True)
class ApiErrorDetails:
    """Structured ``error.details``, shared by all endpoint families."""

    errors: dict[str, ApiFieldError] | None = None
    items: list[ApiItemError] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if self.errors is not None:
            data["errors"] = {field: error.to_dict() for field, error in self.errors.items()}
        if self.items is not None:
            data["items"] = [item.to_dict() for item in self.items]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApiErrorDetails:
        return cls(
            errors=_field_errors(data, "errors") if data.get("errors") is not None else None,
            items=_req_items(data, "items", ApiItemError.from_dict)
            if data.get("items") is not None
            else None,
        )
