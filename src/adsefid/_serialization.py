from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeVar

from .exceptions import AdsefidValidationError

_T = TypeVar("_T")

LOCAL_ID_PATTERN = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9\-_.:]{0,34}[A-Za-z0-9])?$")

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
    arrive exact; an integer converts directly.
    """
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise TypeError(f"expected a JSON number, got {type(value).__name__}")
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError("expected a finite JSON number")
    return result


def _field(data: dict[str, Any], key: str, expected: type[_T]) -> _T:
    value = data[key]
    if not isinstance(value, expected) or (isinstance(value, bool) and expected is not bool):
        raise TypeError(f"{key!r} must be {expected.__name__}, got {type(value).__name__}")
    return value


def req_str(data: dict[str, Any], key: str) -> str:
    return _field(data, key, str)


def req_int(data: dict[str, Any], key: str) -> int:
    return _field(data, key, int)


def req_bool(data: dict[str, Any], key: str) -> bool:
    return _field(data, key, bool)


def req_list(data: dict[str, Any], key: str) -> list[Any]:
    return _field(data, key, list)


def req_dict(data: dict[str, Any], key: str) -> dict[str, Any]:
    return _field(data, key, dict)


def req_decimal(data: dict[str, Any], key: str) -> Decimal:
    return to_decimal(data[key])


def opt_str(data: dict[str, Any], key: str) -> str | None:
    if data.get(key) is None:
        return None
    return req_str(data, key)


def opt_datetime(data: dict[str, Any], key: str) -> datetime | None:
    return parse_datetime(opt_str(data, key))


def req_counts(data: dict[str, Any], key: str) -> dict[str, int]:
    counts = req_dict(data, key)
    for count_key, count in counts.items():
        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError(f"{key!r}[{count_key!r}] must be an integer")
    return counts


_FRACTION = re.compile(r"(\.\d+)")


def parse_datetime(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp.

    The service sends fractional seconds with up to 7 digits (``...10.4030292+03:30``),
    and `datetime.fromisoformat` on the Python 3.10 floor accepts only 3 or 6, so the
    fraction is normalized to 6 digits first. A trailing 'Z' is rewritten as well.
    """
    if value is None:
        return None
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
    if not LOCAL_ID_PATTERN.match(local_id):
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


def dedupe_ids(
    message_ids: Sequence[str] | None,
    local_ids: Sequence[str] | None,
    *,
    max_total: int = MAX_STATUS_IDS,
) -> dict[str, list[str]]:
    deduped = {
        key: list(dict.fromkeys(ids))
        for key, ids in (("message_ids", message_ids), ("local_ids", local_ids))
        if ids
    }
    if not deduped:
        raise AdsefidValidationError("At least one of 'message_ids'/'local_ids' is required")
    combined = sum(len(ids) for ids in deduped.values())
    if combined > max_total:
        raise AdsefidValidationError(
            "Combined count of distinct 'message_ids'+'local_ids' must be "
            f"<= {max_total}; got {combined}"
        )
    return deduped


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
