from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeVar

from .exceptions import AdsefidValidationError

_T = TypeVar("_T")

LOCAL_ID_PATTERN = re.compile(r"[A-Za-z0-9]([A-Za-z0-9\-_.:]{0,34}[A-Za-z0-9])?")

SMS_MESSAGE_MAX_LENGTH = 900
MESSENGER_MESSAGE_MAX_LENGTH = 4000
MAX_STATUS_IDS = 2000
MAX_CANCEL_IDS = 2000
MIN_RECEIVE_COUNT = 1
MAX_RECEIVE_COUNT = 499
MAX_MESSENGER_FILE_BYTES = 15 * 1024 * 1024
"""Largest Messenger file content, in bytes: 15 MiB, inclusive."""
MIN_TEMPLATE_TAKE = 1
MAX_TEMPLATE_TAKE = 100


def to_decimal(value: Any) -> Decimal:
    """Exact `Decimal` for a monetary JSON number.

    The transport decodes JSON with `parse_float=Decimal`, so fractional amounts
    arrive exact; an integer converts directly. A string is not a JSON number.
    """
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise TypeError(f"expected a JSON number, got {type(value).__name__}")
    return Decimal(value)


def _present(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        raise KeyError(key)
    return data[key]


def _wrong_type(key: str, expected: str, value: Any) -> TypeError:
    return TypeError(f"{key!r} must be {expected}, got {type(value).__name__}")


def _req_str(data: dict[str, Any], key: str) -> str:
    value = _present(data, key)
    if not isinstance(value, str):
        raise _wrong_type(key, "a string", value)
    return value


def _req_int(data: dict[str, Any], key: str) -> int:
    value = _present(data, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _wrong_type(key, "an integer", value)
    return value


def _req_bool(data: dict[str, Any], key: str) -> bool:
    value = _present(data, key)
    if not isinstance(value, bool):
        raise _wrong_type(key, "a boolean", value)
    return value


def _req_decimal(data: dict[str, Any], key: str) -> Decimal:
    return to_decimal(_present(data, key))


def _req_obj(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = _present(data, key)
    if not isinstance(value, dict):
        raise _wrong_type(key, "an object", value)
    return value


def _req_list(data: dict[str, Any], key: str) -> list[Any]:
    value = _present(data, key)
    if not isinstance(value, list):
        raise _wrong_type(key, "an array", value)
    return value


def _req_items(data: dict[str, Any], key: str, factory: Callable[[dict[str, Any]], _T]) -> list[_T]:
    items = _req_list(data, key)
    for item in items:
        if not isinstance(item, dict):
            raise _wrong_type(key, "an array of objects", item)
    return [factory(item) for item in items]


def _req_counts(data: dict[str, Any], key: str) -> dict[str, int]:
    value = _req_obj(data, key)
    for item in value.values():
        if isinstance(item, bool) or not isinstance(item, int):
            raise _wrong_type(key, "an object of integers", item)
    return dict(value)


def _req_parameters(data: dict[str, Any], key: str) -> dict[str, str | int | float | Decimal]:
    value = _req_obj(data, key)
    for item in value.values():
        if isinstance(item, bool) or not isinstance(item, str | int | Decimal):
            raise _wrong_type(key, "an object of strings or numbers", item)
    return dict(value)


def _opt_str(data: dict[str, Any], key: str) -> str | None:
    return None if data.get(key) is None else _req_str(data, key)


def _opt_datetime(data: dict[str, Any], key: str) -> datetime | None:
    return None if data.get(key) is None else _req_datetime(data, key)


def _req_datetime(data: dict[str, Any], key: str) -> datetime:
    return parse_datetime(_req_str(data, key))


_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,7})?(Z|[+-]\d{2}:\d{2})", re.ASCII
)
_FRACTION = re.compile(r"(\.\d+)")


def parse_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp that carries an offset.

    The service sends fractional seconds with up to 7 digits (``...10.4030292+03:30``),
    and `datetime.fromisoformat` on the Python 3.10 floor accepts only 3 or 6, so the
    fraction is normalized to 6 digits first. A trailing 'Z' is rewritten as well.
    Raises `ValueError` for a value without an offset or outside that shape.
    """
    if not _TIMESTAMP.fullmatch(value):
        raise ValueError(f"not an ISO-8601 timestamp with an offset: {value!r}")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    normalized = _FRACTION.sub(lambda m: (m.group(1) + "000000")[:7], normalized, count=1)
    return datetime.fromisoformat(normalized)


def format_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def validate_local_id(local_id: str | None, *, field_name: str = "local_id") -> None:
    """Validate an optional local_id.

    The service normalizes a blank value to "not supplied" before validating,
    so `None`, `""` and whitespace-only are all accepted and simply omitted.
    """
    if local_id is None or not local_id.strip():
        return
    if not LOCAL_ID_PATTERN.fullmatch(local_id):
        raise AdsefidValidationError(
            f"{field_name!r} must be 1-36 ASCII letters/digits, with '- _ . :' "
            f"allowed only inside (not as first/last character); got {local_id!r}"
        )


def validate_non_empty(value: str | None, *, field_name: str) -> None:
    if value is None or value == "":
        raise AdsefidValidationError(f"{field_name!r} is required and must be non-empty")


def utf16_length(value: str) -> int:
    """Length of `value` in UTF-16 code units.

    The service counts its length limits in UTF-16 code units, so a character
    outside the Basic Multilingual Plane (an emoji, say) costs two. Python's
    `len()` counts code points and would accept a message the service rejects.
    """
    return len(value.encode("utf-16-le")) // 2


def validate_max_length(value: str, *, field_name: str, max_length: int) -> None:
    length = utf16_length(value)
    if length > max_length:
        raise AdsefidValidationError(
            f"{field_name!r} must be at most {max_length} characters; got {length}"
        )


def validate_file_size(size: int) -> None:
    if size > MAX_MESSENGER_FILE_BYTES:
        raise AdsefidValidationError(
            f"'file' must be at most {MAX_MESSENGER_FILE_BYTES} bytes (15 MiB); got {size}"
        )


def id_lookup(
    message_ids: Sequence[str] | None,
    local_ids: Sequence[str] | None,
    *,
    max_total: int = MAX_STATUS_IDS,
) -> dict[str, list[str]]:
    """Deduplicate and validate a message-id/local-id lookup, returning the request body.

    Ids are deduplicated once, in first-seen order, and the limit applies to the
    combined distinct count. A bare `str` is rejected rather than split into characters.
    """
    body: dict[str, list[str]] = {}
    for key, ids in (("message_ids", message_ids), ("local_ids", local_ids)):
        if isinstance(ids, str):
            raise AdsefidValidationError(f"{key!r} must be a sequence of strings, not a str")
        if ids:
            body[key] = list(dict.fromkeys(ids))
    if not body:
        raise AdsefidValidationError("At least one of 'message_ids'/'local_ids' is required")
    combined = sum(len(ids) for ids in body.values())
    if combined > max_total:
        raise AdsefidValidationError(
            "Combined count of distinct 'message_ids'+'local_ids' must be "
            f"<= {max_total}; got {combined}"
        )
    return body


def validate_take(take: int | None) -> None:
    if take is None:
        return
    if not (MIN_TEMPLATE_TAKE <= take <= MAX_TEMPLATE_TAKE):
        raise AdsefidValidationError(
            f"'take' must be between {MIN_TEMPLATE_TAKE} and {MAX_TEMPLATE_TAKE}; got {take}"
        )


def validate_skip(skip: int | None) -> None:
    if skip is None:
        return
    if skip < 0:
        raise AdsefidValidationError(f"'skip' must be non-negative; got {skip}")


def validate_receive_count(count: int | None) -> None:
    if count is None:
        return
    if not (MIN_RECEIVE_COUNT <= count <= MAX_RECEIVE_COUNT):
        raise AdsefidValidationError(
            f"'count' must be between {MIN_RECEIVE_COUNT} and {MAX_RECEIVE_COUNT}; got {count}"
        )
