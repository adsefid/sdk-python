"""Query-string building, URL length, and base URL handling."""

from __future__ import annotations

import pytest

from adsefid import AdsefidValidationError, ClientConfig
from adsefid._base import MAX_REQUEST_TARGET_LENGTH, RequestBuilder, encode_query
from tests.conftest import unwrap


class TestEncodeQuery:
    def test_values_are_escaped(self) -> None:
        assert (
            encode_query({"line_number": "a b", "since": "c&d"}) == "line_number=a%20b&since=c%26d"
        )

    def test_empty_and_missing_values_are_omitted(self) -> None:
        assert encode_query({"a": "", "b": None, "count": 3}) == "count=3"
        assert encode_query(None) == ""


_RECEIVE_PATH = "/v1/sms/receive"
_RECEIVE_PREFIX = len(_RECEIVE_PATH) + 1 + len("line_number=")
_EMPTY_LIST = b'{"status":"success","data":{"messages":[]}}'


@pytest.mark.parametrize(
    ("base_path", "extra", "accepted"),
    [
        ("", 0, True),
        ("", 1, False),
        ("/webservice/api", 0, True),
        ("/webservice/api", 1, False),
    ],
    ids=["8000 ok", "8001 rejected", "8000 ok with base path", "8001 rejected with base path"],
)
async def test_the_get_target_limit_is_8000_characters_including_the_base_path(
    flavor, base_path, extra, accepted
) -> None:
    from tests.helpers.transport import API_KEY, BASE_URL, async_client, sync_client  # noqa: F401

    client, recorder = (sync_client if flavor == "sync" else async_client)(content=_EMPTY_LIST)
    client._builder = RequestBuilder(BASE_URL + base_path, API_KEY, "ua")
    length = MAX_REQUEST_TARGET_LENGTH - len(base_path) - _RECEIVE_PREFIX + extra

    def call():
        return client.sms.get_received(line_number="a" * length)

    if accepted:
        await unwrap(call())
        assert recorder.only.url.path == base_path + _RECEIVE_PATH
        assert len(recorder.only.url.raw_path) == MAX_REQUEST_TARGET_LENGTH
    else:
        with pytest.raises(AdsefidValidationError):
            await unwrap(call())
        assert not recorder.requests


@pytest.mark.parametrize("base_url", ["/webservice/api", "/webservice/api/", " /webservice/api "])
async def test_a_base_url_path_is_kept(make_client, base_url) -> None:
    from tests.helpers.transport import BASE_URL

    client, recorder = make_client(content=_EMPTY_LIST)
    client._builder = RequestBuilder(
        ClientConfig(api_key="k", base_url=BASE_URL + base_url).base_url, "k", "ua"
    )

    await unwrap(client.sms.get_received(line_number="1"))

    assert recorder.only.url.path == "/webservice/api/v1/sms/receive"


def _ids(count: int) -> list[str]:
    return [f"0195ff8c-55aa-7e74-a337-{i:012d}" for i in range(count)]


@pytest.mark.parametrize("area", ["sms", "messenger"])
@pytest.mark.parametrize("count", [0, 2000, 2001])
async def test_status_uses_a_query_body_with_the_combined_distinct_limit(
    make_client, area, count
) -> None:
    client, recorder = make_client(content=b'{"status":"success","data":{"receptors":[]}}')
    message_ids = _ids(count // 2)
    local_ids = _ids(count - count // 2)
    resource = getattr(client, area)

    def call():
        return resource.get_status(
            message_ids=tuple(message_ids + message_ids), local_ids=local_ids
        )

    if count == 0 or count > 2000:
        with pytest.raises(AdsefidValidationError):
            await unwrap(call())
        assert not recorder.requests
    else:
        assert (await unwrap(call())).receptors == []
        assert recorder.only.method == "QUERY"
        assert not recorder.only.params
        assert recorder.only.json == {"message_ids": message_ids, "local_ids": local_ids}
        assert recorder.only.headers["content-type"] == "application/json"


@pytest.mark.parametrize("area", ["sms", "messenger"])
async def test_status_deduplicates_once_and_rejects_a_bare_string(make_client, area) -> None:
    client, recorder = make_client(content=b'{"status":"success","data":{"receptors":[]}}')
    resource = getattr(client, area)

    await unwrap(resource.get_status(message_ids=["a", "b", "a"], local_ids=["x", "x"]))
    assert recorder.only.json == {"message_ids": ["a", "b"], "local_ids": ["x"]}

    with pytest.raises(AdsefidValidationError):
        await unwrap(resource.get_status(message_ids="abc"))
    assert len(recorder.requests) == 1
