from __future__ import annotations

import math
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError, version
from urllib.parse import urlsplit

from .exceptions import AdsefidValidationError

try:
    SDK_VERSION = version("adsefid")
except PackageNotFoundError:
    SDK_VERSION = "0+unknown"

DEFAULT_BASE_URL = "https://api.adsefid.com"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_USER_AGENT = f"adsefid-python/{SDK_VERSION}"


def _is_header_safe(value: str) -> bool:
    return value.isascii() and "\r" not in value and "\n" not in value


@dataclass(frozen=True, slots=True)
class ClientConfig:
    """Resolved client configuration shared by all resource requests."""

    api_key: str = field(repr=False)
    base_url: str = DEFAULT_BASE_URL
    timeout: float = DEFAULT_TIMEOUT_SECONDS
    user_agent: str = DEFAULT_USER_AGENT

    def __post_init__(self) -> None:
        # Fail here rather than letting a bad key surface later as a confusing 401
        # or as a raw encoding error from httpx. The sibling SDKs reject it too.
        if not self.api_key.strip():
            raise AdsefidValidationError("api_key is required and must be non-blank")
        if not _is_header_safe(self.api_key):
            raise AdsefidValidationError("api_key must be ASCII and contain no line breaks")
        base_url = self.base_url.strip()
        try:
            parts = urlsplit(base_url)
        except ValueError as exc:
            raise AdsefidValidationError("base_url must be an absolute http(s) URL") from exc
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise AdsefidValidationError("base_url must be an absolute http(s) URL")
        if "?" in base_url or "#" in base_url:
            raise AdsefidValidationError("base_url must not contain a query or fragment")
        object.__setattr__(self, "base_url", base_url)
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise AdsefidValidationError("timeout must be a positive, finite number of seconds")
        if not self.user_agent.strip() or not _is_header_safe(self.user_agent):
            raise AdsefidValidationError(
                "user_agent must be non-blank ASCII and contain no line breaks"
            )
