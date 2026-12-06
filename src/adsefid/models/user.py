from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from .._serialization import (
    opt_datetime,
    opt_str,
    req_bool,
    req_decimal,
    req_dict,
    req_int,
    req_list,
    req_str,
)
from ..enums import LineSelector, TemplateParameterType, TemplateState, coerce_enum

# --------------------------------------------------------------------------
# 6.1 GET /v1/user/info
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AccountInfo:
    name: str
    company_name: str | None
    credit_left: Decimal
    email: str | None
    phone: str | None
    account_status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AccountInfo:
        return cls(
            name=req_str(data, "name"),
            company_name=opt_str(data, "company_name"),
            credit_left=req_decimal(data, "credit_left"),
            email=opt_str(data, "email"),
            phone=opt_str(data, "phone"),
            account_status=req_str(data, "account_status"),
        )


# --------------------------------------------------------------------------
# 6.2 GET /v1/user/lines
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UserLine:
    line_number: str
    line_selector: LineSelector | int
    line_name: str
    enabled: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UserLine:
        return cls(
            line_number=req_str(data, "line_number"),
            line_selector=coerce_enum(LineSelector, req_int(data, "line_selector")),
            line_name=req_str(data, "line_name"),
            enabled=req_bool(data, "enabled"),
        )


# --------------------------------------------------------------------------
# 6.3 GET /v1/user/profiles
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UserProfile:
    id: str
    name: str
    messenger: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UserProfile:
        return cls(
            id=req_str(data, "id"), name=req_str(data, "name"), messenger=req_str(data, "messenger")
        )


# --------------------------------------------------------------------------
# 6.4 GET /v1/user/templates
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GetTemplatesRequest:
    state: TemplateState | None = None
    skip: int | None = None
    take: int | None = None

    def to_query_params(self) -> dict[str, str]:
        params: dict[str, str] = {}
        if self.state is not None:
            params["state"] = self.state.value
        if self.skip is not None:
            params["skip"] = str(self.skip)
        if self.take is not None:
            params["take"] = str(self.take)
        return params


@dataclass(frozen=True, slots=True)
class UserTemplate:
    template_id: str
    content: str
    parameters: dict[str, TemplateParameterType | str]
    state: TemplateState | str
    description: str | None
    created_at: datetime | None
    updated_at: datetime | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UserTemplate:
        parameters: dict[str, TemplateParameterType | str] = {
            key: coerce_enum(TemplateParameterType, value)
            for key, value in req_dict(data, "parameters").items()
        }
        return cls(
            template_id=req_str(data, "template_id"),
            content=req_str(data, "content"),
            parameters=parameters,
            state=coerce_enum(TemplateState, req_str(data, "state")),
            description=opt_str(data, "description"),
            created_at=opt_datetime(data, "created_at"),
            updated_at=opt_datetime(data, "updated_at"),
        )


@dataclass(frozen=True, slots=True)
class GetUserTemplatesResponse:
    items: list[UserTemplate]
    total: int

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GetUserTemplatesResponse:
        return cls(
            items=[UserTemplate.from_dict(item) for item in req_list(data, "items")],
            total=req_int(data, "total"),
        )
