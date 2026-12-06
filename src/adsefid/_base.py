from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any, NoReturn, TypeVar
from urllib.parse import quote, urlsplit

import httpx

from .enums import WebServiceResponseCode, parse_response_code
from .exceptions import (
    AdsefidApiError,
    AdsefidRateLimitError,
    AdsefidTransportError,
    AdsefidValidationError,
)
from .models.errors import ApiErrorDetails

API_KEY_HEADER = "X-API-KEY"
_RATE_LIMIT_RAW_CODES = {
    WebServiceResponseCode.MESSAGE_LIMIT_REACHED.value,
    WebServiceResponseCode.REQUEST_LIMIT_REACHED.value,
}
UNKNOWN_ERROR_CODE = -1
_HTTP_TOO_MANY_REQUESTS = 429
_SHAPE_ERRORS = (KeyError, TypeError, ValueError, AttributeError, ArithmeticError)
_T = TypeVar("_T")


QueryValue = str | int | None

MAX_REQUEST_TARGET_LENGTH = 8000
"""Longest path-and-query the SDK sends.

The service sits behind a proxy that rejects request lines over 8 KiB with an HTML
414, so a GET with a very long query is refused locally.
"""

METHOD_GET = "GET"


def encode_query(params: Mapping[str, QueryValue] | None) -> str:
    pairs = [
        f"{key}={quote(str(value), safe='')}"
        for key, value in (params or {}).items()
        if value is not None and str(value)
    ]
    return "&".join(pairs)


class RequestBuilder:
    """Per-client request builder; the base URL, base path length and headers are fixed once."""

    def __init__(self, base_url: str, api_key: str, user_agent: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._base_path_length = len(urlsplit(self._base_url).path)
        self._headers = {API_KEY_HEADER: api_key, "User-Agent": user_agent}

    def build(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        query_params: Mapping[str, QueryValue] | None = None,
        files: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        endpoint = "/" + path.lstrip("/")
        url = self._base_url + endpoint
        query = encode_query(query_params)
        if query:
            url = f"{url}?{query}"
        if method == METHOD_GET:
            target_length = (
                self._base_path_length + len(endpoint) + (len(query) + 1 if query else 0)
            )
            if target_length > MAX_REQUEST_TARGET_LENGTH:
                raise AdsefidValidationError(
                    f"The request URL is {target_length} characters long, over the "
                    f"{MAX_REQUEST_TARGET_LENGTH} the service accepts."
                )
        kwargs: dict[str, Any] = {"method": method, "url": url, "headers": self._headers}
        if json_body is not None:
            kwargs["json"] = json_body
        if files is not None:
            kwargs["files"] = files
        return kwargs


def parse_success_data(http_status_code: int, raw_body: bytes) -> dict[str, Any] | list[Any]:
    parsed: Any = None
    if raw_body:
        try:
            parsed = json.loads(raw_body, parse_float=Decimal)
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = None

    is_success = 200 <= http_status_code < 300
    if isinstance(parsed, dict) and parsed.get("status") == "success" and is_success:
        data = parsed.get("data")
        if not isinstance(data, dict | list):
            # A success envelope with no usable payload is a malformed response,
            # not a successful call. Returning {} here would push the failure
            # into a model's from_dict as a bare KeyError.
            raise AdsefidTransportError(
                "The API returned a success envelope with a missing or unusable 'data' payload"
            )
        return data

    has_error_envelope = isinstance(parsed, dict) and isinstance(parsed.get("error"), dict)
    if is_success and not has_error_envelope:
        raise AdsefidTransportError(
            f"The API returned HTTP {http_status_code} with a malformed success envelope"
        )
    _raise_api_error(http_status_code, parsed)


def _raise_api_error(http_status_code: int, parsed: Any) -> NoReturn:
    if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
        error = parsed["error"]
        raw_code = error.get("code")
        name = error.get("name") or f"HTTP_{http_status_code}"
        raw_details = error.get("details")
        details: ApiErrorDetails | None = None
        if isinstance(raw_details, dict):
            try:
                details = ApiErrorDetails.from_dict(raw_details)
            except _SHAPE_ERRORS:
                details = None
        code: WebServiceResponseCode | int
        if isinstance(raw_code, int) and not isinstance(raw_code, bool):
            enum_code, raw_code_int = parse_response_code(raw_code)
            code = enum_code if enum_code is not None else raw_code_int
        else:
            raw_code_int = UNKNOWN_ERROR_CODE
            code = raw_code_int
        message = f"adsefid API error {name} (code={raw_code_int}, http={http_status_code})"
        if raw_code_int in _RATE_LIMIT_RAW_CODES or http_status_code == _HTTP_TOO_MANY_REQUESTS:
            raise AdsefidRateLimitError(
                message, code=code, name=name, http_status_code=http_status_code, details=details
            )
        raise AdsefidApiError(
            message, code=code, name=name, http_status_code=http_status_code, details=details
        )

    if http_status_code == _HTTP_TOO_MANY_REQUESTS:
        raise AdsefidRateLimitError(
            "HTTP 429 rate limited (response body was empty or not a recognized error envelope)",
            code=WebServiceResponseCode.REQUEST_LIMIT_REACHED,
            name="RATE_LIMITED",
            http_status_code=http_status_code,
            details=None,
        )

    raise AdsefidApiError(
        f"HTTP {http_status_code} error with no parseable error envelope",
        code=UNKNOWN_ERROR_CODE,
        name="UNKNOWN_ERROR",
        http_status_code=http_status_code,
        details=None,
    )


def wrap_transport_error(exc: httpx.RequestError) -> AdsefidTransportError:
    return AdsefidTransportError(f"Transport error while calling adsefid API: {exc}")


def expect_object(data: dict[str, Any] | list[Any]) -> dict[str, Any]:
    """Narrow a success payload to the JSON object an endpoint documents.

    A list where an object was expected is a malformed response, surfaced as
    `AdsefidTransportError` rather than as a bare `TypeError`/`KeyError` from a
    model's `from_dict`.
    """
    if not isinstance(data, dict):
        raise AdsefidTransportError(
            "The API returned a JSON array where an object payload was expected"
        )
    return data


def expect_list(data: dict[str, Any] | list[Any]) -> list[Any]:
    """Narrow a success payload to the JSON array an endpoint documents."""
    if not isinstance(data, list):
        raise AdsefidTransportError(
            "The API returned a JSON object where an array payload was expected"
        )
    return data


def parse_object(factory: Callable[[dict[str, Any]], _T], data: dict[str, Any] | list[Any]) -> _T:
    """Build a model from an object payload; a malformed body becomes `AdsefidTransportError`."""
    obj = expect_object(data)
    try:
        return factory(obj)
    except _SHAPE_ERRORS as exc:
        raise AdsefidTransportError(f"The API response had an unexpected shape: {exc!r}") from exc


def parse_list(
    factory: Callable[[dict[str, Any]], _T], data: dict[str, Any] | list[Any]
) -> list[_T]:
    """Build models from an array payload; a malformed body becomes `AdsefidTransportError`."""
    items = expect_list(data)
    try:
        return [factory(item) for item in items]
    except _SHAPE_ERRORS as exc:
        raise AdsefidTransportError(f"The API response had an unexpected shape: {exc!r}") from exc
