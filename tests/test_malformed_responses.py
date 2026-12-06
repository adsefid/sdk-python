"""A success body with a missing or wrongly typed required field is a transport error."""

from __future__ import annotations

import json
from typing import Any

import pytest

from adsefid import (
    AdsefidTransportError,
    CancelMessengerRequest,
    CancelSmsRequest,
    SendSingleSmsRequest,
)
from tests.conftest import unwrap
from tests.helpers.fixtures import fixture_json

MISSING = object()

SEND_SINGLE = (
    "envelopes/sms.send_single.success.json",
    lambda c: c.sms.send_single(SendSingleSmsRequest(receptor="r", line_number="l", message="m")),
)
GET_STATUS = (
    "envelopes/sms.get_status.success.json",
    lambda c: c.sms.get_status(message_ids=["m"]),
)
BULK = (
    "envelopes/messenger.send_bulk.success.json",
    lambda c: c.messenger.send_bulk(_bulk_request()),
)
CANCEL = (
    "envelopes/sms.cancel.success.json",
    lambda c: c.sms.cancel(CancelSmsRequest(message_ids=["m"])),
)
CANCEL_MESSENGER = (
    "envelopes/messenger.cancel.success.json",
    lambda c: c.messenger.cancel(CancelMessengerRequest(message_ids=["m"])),
)
INFO = ("envelopes/user.get_info.success.json", lambda c: c.user.get_info())
TEMPLATES = ("envelopes/user.get_templates.success.json", lambda c: c.user.get_templates())


def _bulk_request() -> Any:
    from adsefid import MessengerBulkReceptor, SendBulkMessengerRequest

    return SendBulkMessengerRequest(
        receptors=[MessengerBulkReceptor(receptor="r")], message="m", profile="p"
    )


def _mutate(payload: Any, path: tuple[str | int, ...], value: Any) -> None:
    for key in path[:-1]:
        payload = payload[key]
    if value is MISSING:
        del payload[path[-1]]
    else:
        payload[path[-1]] = value


@pytest.mark.parametrize(
    ("case", "path", "value"),
    [
        pytest.param(INFO, ("name",), 7, id="str field is an int"),
        pytest.param(INFO, ("account_status",), MISSING, id="missing str"),
        pytest.param(INFO, ("credit_left",), "1250000", id="string money"),
        pytest.param(INFO, ("credit_left",), True, id="bool money"),
        pytest.param(INFO, ("credit_left",), MISSING, id="missing money"),
        pytest.param(INFO, ("email",), 5, id="nullable str is an int"),
        pytest.param(SEND_SINGLE, ("status",), "1000", id="string status"),
        pytest.param(SEND_SINGLE, ("status",), True, id="bool status"),
        pytest.param(SEND_SINGLE, ("status",), 1000.5, id="float status"),
        pytest.param(SEND_SINGLE, ("segment_count",), "1", id="string int"),
        pytest.param(SEND_SINGLE, ("segment_count",), True, id="bool int"),
        pytest.param(SEND_SINGLE, ("hide",), 1, id="int bool"),
        pytest.param(SEND_SINGLE, ("hide",), MISSING, id="missing bool"),
        pytest.param(SEND_SINGLE, ("line_selector",), "0", id="string selector"),
        pytest.param(SEND_SINGLE, ("cost",), "1.5", id="string cost"),
        pytest.param(SEND_SINGLE, ("send_time",), 12, id="timestamp is an int"),
        pytest.param(GET_STATUS, ("receptors",), MISSING, id="missing list"),
        pytest.param(GET_STATUS, ("receptors",), {}, id="list is an object"),
        pytest.param(GET_STATUS, ("receptors", 0, "status"), "1002", id="item string status"),
        pytest.param(BULK, ("counts",), MISSING, id="missing counts"),
        pytest.param(BULK, ("counts",), [], id="counts is a list"),
        pytest.param(BULK, ("counts", "1000"), "2", id="count is a string"),
        pytest.param(BULK, ("receptors",), MISSING, id="missing receptors"),
        pytest.param(BULK, ("total_count",), False, id="bool total"),
        pytest.param(CANCEL, ("cancelled_messages",), MISSING, id="missing cancelled"),
        pytest.param(CANCEL, ("failed_to_cancel",), MISSING, id="missing failed"),
        pytest.param(CANCEL_MESSENGER, ("failed_to_cancel",), "x", id="failed is a string"),
        pytest.param(TEMPLATES, ("items",), MISSING, id="missing items"),
        pytest.param(TEMPLATES, ("total",), True, id="bool total templates"),
        pytest.param(TEMPLATES, ("items", 0, "parameters"), MISSING, id="missing parameters"),
        pytest.param(TEMPLATES, ("items", 0, "state"), 3, id="state is an int"),
    ],
)
async def test_a_malformed_success_body_is_a_transport_error(
    make_client, case, path, value
) -> None:
    fixture, call = case
    envelope = fixture_json(fixture)
    _mutate(envelope["data"], path, value)
    client, _ = make_client(content=json.dumps(envelope).encode())

    with pytest.raises(AdsefidTransportError):
        await unwrap(call(client))


@pytest.mark.parametrize(
    ("case", "path", "value"),
    [
        pytest.param(INFO, ("email",), None, id="null email"),
        pytest.param(INFO, ("phone",), MISSING, id="missing phone"),
        pytest.param(SEND_SINGLE, ("local_id",), None, id="null local id"),
        pytest.param(SEND_SINGLE, ("send_time",), None, id="null send time"),
        pytest.param(SEND_SINGLE, ("status",), 1998, id="unknown status"),
        pytest.param(SEND_SINGLE, ("line_selector",), 99, id="unknown selector"),
        pytest.param(SEND_SINGLE, ("future_field",), {"a": 1}, id="additional field"),
    ],
)
async def test_nullable_and_unknown_values_are_still_accepted(
    make_client, case, path, value
) -> None:
    fixture, call = case
    envelope = fixture_json(fixture)
    _mutate(envelope["data"], path, value)
    client, _ = make_client(content=json.dumps(envelope).encode())

    await unwrap(call(client))
