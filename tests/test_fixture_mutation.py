"""Deterministic mutation walk over the golden success and webhook fixtures.

Every variant must decode or raise the SDK's typed error, never a raw
`KeyError`/`TypeError`. A deleted required key or a wrong-typed value must raise,
and a null nullable field must decode.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest

from adsefid import AdsefidTransportError, AdsefidWebhookVerificationError, verify_and_parse_webhook
from adsefid._base import parse_list, parse_object, parse_success_data
from adsefid.models.common import CancelResponse, StatusResponse
from adsefid.models.messenger import (
    SendBulkMessengerResponse,
    SendP2PMessengerResponse,
    SendSingleMessengerResponse,
    SendTemplateMessengerResponse,
    UploadMessengerFileResponse,
)
from adsefid.models.sms import (
    GetReceivedSmsResponse,
    SendBulkSmsResponse,
    SendP2PSmsResponse,
    SendSingleSmsResponse,
    SendTemplateSmsResponse,
)
from adsefid.models.user import AccountInfo, GetUserTemplatesResponse, UserLine, UserProfile
from tests.helpers.fixtures import FIXTURES_DIR, fixture_bytes, fixture_json
from tests.helpers.webhook_sign import now_timestamp, sign

Path = tuple[str | int, ...]

OBJECT_FIXTURES: dict[str, Callable[[Any], Any]] = {
    "sms.send_single.success": lambda d: parse_object(SendSingleSmsResponse.from_dict, d),
    "sms.send_bulk.partial_success": lambda d: parse_object(SendBulkSmsResponse.from_dict, d),
    "sms.send_p2p.partial_success": lambda d: parse_object(SendP2PSmsResponse.from_dict, d),
    "sms.send_template.success": lambda d: parse_object(SendTemplateSmsResponse.from_dict, d),
    "sms.send_template.live": lambda d: parse_object(SendTemplateSmsResponse.from_dict, d),
    "sms.get_received.success": lambda d: parse_object(GetReceivedSmsResponse.from_dict, d),
    "sms.get_status.success": lambda d: parse_object(StatusResponse.from_dict, d),
    "sms.get_status.live": lambda d: parse_object(StatusResponse.from_dict, d),
    "messenger.get_status.success": lambda d: parse_object(StatusResponse.from_dict, d),
    "sms.cancel.success": lambda d: parse_object(CancelResponse.from_dict, d),
    "messenger.cancel.success": lambda d: parse_object(CancelResponse.from_dict, d),
    "cancel.partial_success": lambda d: parse_object(CancelResponse.from_dict, d),
    "messenger.send_single.success": lambda d: parse_object(
        SendSingleMessengerResponse.from_dict, d
    ),
    "messenger.send_bulk.success": lambda d: parse_object(SendBulkMessengerResponse.from_dict, d),
    "messenger.send_bulk.partial_success": lambda d: parse_object(
        SendBulkMessengerResponse.from_dict, d
    ),
    "messenger.send_p2p.success": lambda d: parse_object(SendP2PMessengerResponse.from_dict, d),
    "messenger.send_p2p.partial_success": lambda d: parse_object(
        SendP2PMessengerResponse.from_dict, d
    ),
    "messenger.send_template.success": lambda d: parse_object(
        SendTemplateMessengerResponse.from_dict, d
    ),
    "messenger.upload_file.success": lambda d: parse_object(
        UploadMessengerFileResponse.from_dict, d
    ),
    "user.get_info.success": lambda d: parse_object(AccountInfo.from_dict, d),
    "user.get_info.live": lambda d: parse_object(AccountInfo.from_dict, d),
    "user.get_lines.success": lambda d: parse_list(UserLine.from_dict, d),
    "user.get_profiles.success": lambda d: parse_list(UserProfile.from_dict, d),
    "user.get_templates.success": lambda d: parse_object(GetUserTemplatesResponse.from_dict, d),
    "user.get_templates.live": lambda d: parse_object(GetUserTemplatesResponse.from_dict, d),
    "user.get_templates.unknown_type": lambda d: parse_object(
        GetUserTemplatesResponse.from_dict, d
    ),
}

NULLABLE_STRINGS = {"local_id", "message_id", "company_name", "email", "phone", "description"}
NULLABLE_TIMESTAMPS = {
    "send_time",
    "expiry_date",
    "receive_date",
    "delivery_time",
    "created_at",
    "updated_at",
}
FREE_FORM = {"parameters", "counts"}
MONEY = {"cost", "total_cost", "credit_left"}
VARIANTS: list[Any] = [None, "junk", 12345, True, [], {}]


def _kind(value: Any, key: str | int | None) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | Decimal):
        return "number" if key in MONEY else ("int" if isinstance(value, int) else "decimal")
    return type(value).__name__


def _walk(node: Any, path: Path = ()) -> Iterator[tuple[Path, Any]]:
    yield path, node
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, (*path, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, (*path, index))


def _at(root: Any, path: Path) -> Any:
    for step in path:
        root = root[step]
    return root


def _nullable_string(name: str, path: Path) -> bool:
    key = path[-1]
    if key == "message_id":
        return len(path) > 1 and "get_status" not in name
    return key in NULLABLE_STRINGS


def _mutations(
    name: str, root: Any, strict_skip: set[str]
) -> Iterator[tuple[Any, bool | None, str]]:
    """Yield (mutated copy, must_raise, label); `must_raise` None means either outcome."""
    for path, value in _walk(root):
        if not path:
            continue
        key = path[-1]
        parent = _at(root, path[:-1])
        inside_free_form = any(step in FREE_FORM for step in path[:-1])
        loose = inside_free_form or key in strict_skip or key in FREE_FORM
        if isinstance(parent, dict):
            deleted = copy.deepcopy(root)
            del _at(deleted, path[:-1])[key]
            required = (
                not (_nullable_string(name, path) or key in NULLABLE_TIMESTAMPS) and not loose
            )
            yield deleted, True if required else (None if loose else False), f"delete {path}"
        for variant in VARIANTS:
            mutated = copy.deepcopy(root)
            _at(mutated, path[:-1])[key] = variant
            same_kind = _kind(variant, key) == _kind(value, key)
            if loose:
                expect: bool | None = None
            elif _nullable_string(name, path):
                expect = not (variant is None or isinstance(variant, str))
            elif key in NULLABLE_TIMESTAMPS | {"occurred_at"}:
                expect = not (variant is None and key in NULLABLE_TIMESTAMPS)
            elif isinstance(key, int):
                expect = None
            else:
                expect = not same_kind
            yield mutated, expect, f"set {path} = {variant!r}"


@pytest.mark.parametrize("name", sorted(OBJECT_FIXTURES))
def test_every_success_fixture_decodes_and_survives_mutation(name: str) -> None:
    body = fixture_bytes(f"envelopes/{name}.json")
    parse = OBJECT_FIXTURES[name]
    data = parse_success_data(200, body)
    parse(data)

    for mutated, must_raise, label in _mutations(name, data, set()):
        try:
            parse(mutated)
        except AdsefidTransportError:
            assert must_raise is not False, f"{name}: {label} raised but should decode"
        else:
            assert must_raise is not True, f"{name}: {label} decoded but should raise"


@pytest.mark.parametrize("name", sorted(OBJECT_FIXTURES))
def test_a_truncated_success_body_is_a_transport_error(name: str) -> None:
    body = fixture_bytes(f"envelopes/{name}.json")

    for cut in range(0, len(body.rstrip()) - 1, 7):
        with pytest.raises(AdsefidTransportError):
            parse_success_data(200, body[:cut])


@pytest.mark.parametrize("field", sorted(NULLABLE_TIMESTAMPS))
@pytest.mark.parametrize(
    "junk", ["", "now", "1", "2026-04-04T11:00:00", "2026-04-04T11:00:00.12345678Z"]
)
def test_junk_timestamps_are_transport_errors(field: str, junk: str) -> None:
    covered = 0
    for name, parse in OBJECT_FIXTURES.items():
        data = parse_success_data(200, fixture_bytes(f"envelopes/{name}.json"))
        for path, value in _walk(data):
            if path and path[-1] == field and isinstance(value, str):
                mutated = copy.deepcopy(data)
                _at(mutated, path[:-1])[field] = junk
                with pytest.raises(AdsefidTransportError):
                    parse(mutated)
                covered += 1
    assert covered


WEBHOOK_FIXTURES = ["receive", "status", "messenger_status"]
SECRET = fixture_json("webhooks/signature_vector.json")["secret"]


def _verify(payload: Any) -> None:
    body = json.dumps(payload).encode()
    timestamp = now_timestamp()
    verify_and_parse_webhook(body, sign(SECRET, timestamp, body), timestamp, SECRET)


@pytest.mark.parametrize("name", WEBHOOK_FIXTURES)
def test_every_webhook_fixture_decodes_and_survives_mutation(name: str) -> None:
    payload = json.loads((FIXTURES_DIR / f"webhooks/{name}.body.json").read_bytes())
    _verify(payload)

    for mutated, must_raise, label in _mutations(name, payload, {"type"}):
        try:
            _verify(mutated)
        except AdsefidWebhookVerificationError:
            assert must_raise is not False, f"{name}: {label} raised but should decode"
        else:
            assert must_raise is not True, f"{name}: {label} decoded but should raise"
