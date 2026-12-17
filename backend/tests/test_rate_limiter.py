"""The rate limiter keys on the real peer and believes X-Forwarded-For only from trusted proxies."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.api.middleware import InMemoryRateLimiter


def _request(peer, forwarded=None):
    headers = {"X-Forwarded-For": forwarded} if forwarded is not None else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_forwarded_header_is_ignored_from_an_untrusted_peer():
    limiter = InMemoryRateLimiter(max_calls=2, window_seconds=60, trusted_proxies=[])
    limiter.check(_request("127.0.0.1", "10.0.0.1"))
    limiter.check(_request("127.0.0.1", "10.0.0.2"))
    # A fresh made-up address each time no longer buys a fresh bucket.
    with pytest.raises(HTTPException) as exc:
        limiter.check(_request("127.0.0.1", "10.0.0.3"))
    assert exc.value.status_code == 429


def test_trusted_proxy_passes_the_client_address_through():
    limiter = InMemoryRateLimiter(max_calls=1, window_seconds=60, trusted_proxies=["127.0.0.1"])
    assert limiter._client_key(_request("127.0.0.1", "203.0.113.7")) == "203.0.113.7"
    limiter.check(_request("127.0.0.1", "203.0.113.7"))
    limiter.check(_request("127.0.0.1", "203.0.113.8"))
    with pytest.raises(HTTPException):
        limiter.check(_request("127.0.0.1", "203.0.113.7"))


def test_client_cannot_spoof_hops_in_front_of_the_proxy():
    limiter = InMemoryRateLimiter(max_calls=1, window_seconds=60, trusted_proxies=["127.0.0.1"])
    # The client sent "X-Forwarded-For: 1.2.3.4"; the proxy appended the real address.
    assert limiter._client_key(_request("127.0.0.1", "1.2.3.4, 203.0.113.7")) == "203.0.113.7"


def test_chain_of_trusted_proxies_is_skipped():
    limiter = InMemoryRateLimiter(max_calls=1, window_seconds=60, trusted_proxies=["127.0.0.1", "10.0.0.5"])
    assert limiter._client_key(_request("127.0.0.1", "203.0.113.7, 10.0.0.5")) == "203.0.113.7"


def test_trusted_proxy_without_header_counts_as_itself():
    limiter = InMemoryRateLimiter(max_calls=1, window_seconds=60, trusted_proxies=["127.0.0.1"])
    assert limiter._client_key(_request("127.0.0.1")) == "127.0.0.1"


def test_default_trusts_no_proxy():
    limiter = InMemoryRateLimiter(max_calls=1, window_seconds=60)
    assert limiter._client_key(_request("127.0.0.1", "203.0.113.7")) == "127.0.0.1"
