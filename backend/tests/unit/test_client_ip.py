from types import SimpleNamespace

from starlette.requests import Request

from app.auth.ratelimit import EDGE_HEADER, client_ip
from tests.conftest import make_settings

EDGE = "e" * 40
PEER = "10.1.2.3"


def build(settings, headers: dict[str, str | list[str]] | None = None) -> Request:
    raw: list[tuple[bytes, bytes]] = []
    for name, value in (headers or {}).items():
        for item in value if isinstance(value, list) else [value]:
            raw.append((name.lower().encode(), item.encode()))
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": raw,
        "client": (PEER, 5000),
        "app": SimpleNamespace(state=SimpleNamespace(settings=settings)),
    }
    return Request(scope)


def test_without_any_proxy_setting_the_peer_is_used_and_headers_are_ignored():
    request = build(make_settings(), {"x-forwarded-for": "1.1.1.1", "x-real-ip": "2.2.2.2"})
    assert client_ip(request) == PEER


def test_one_trusted_hop_uses_the_last_forwarded_address_not_the_first():
    settings = make_settings(trusted_proxy_hops=1)
    request = build(settings, {"x-forwarded-for": "6.6.6.6, 203.0.113.9"})
    assert client_ip(request) == "203.0.113.9"


def test_a_spoofed_leading_address_cannot_change_the_key():
    settings = make_settings(trusted_proxy_hops=1)
    first = client_ip(build(settings, {"x-forwarded-for": "6.6.6.6, 203.0.113.9"}))
    second = client_ip(build(settings, {"x-forwarded-for": "7.7.7.7, 203.0.113.9"}))
    assert first == second


def test_header_split_over_several_lines_is_joined():
    settings = make_settings(trusted_proxy_hops=1)
    request = build(settings, {"x-forwarded-for": ["6.6.6.6", "203.0.113.9"]})
    assert client_ip(request) == "203.0.113.9"


def test_too_few_forwarded_entries_fall_back_to_the_peer():
    settings = make_settings(trusted_proxy_hops=2)
    assert client_ip(build(settings, {"x-forwarded-for": "203.0.113.9"})) == PEER


def test_a_malformed_forwarded_entry_falls_back_to_the_peer():
    settings = make_settings(trusted_proxy_hops=1)
    assert client_ip(build(settings, {"x-forwarded-for": "not-an-address"})) == PEER


def test_the_edge_secret_makes_the_visitor_address_trusted():
    settings = make_settings(edge_shared_secret=EDGE, trusted_proxy_hops=1)
    request = build(
        settings,
        {
            EDGE_HEADER: EDGE,
            "x-real-ip": "198.51.100.7",
            "x-forwarded-for": "198.51.100.7, 10.9.9.9",
        },
    )
    assert client_ip(request) == "198.51.100.7"


def test_the_edge_secret_falls_back_to_the_first_forwarded_entry():
    settings = make_settings(edge_shared_secret=EDGE, trusted_proxy_hops=1)
    request = build(settings, {EDGE_HEADER: EDGE, "x-forwarded-for": "198.51.100.7, 10.9.9.9"})
    assert client_ip(request) == "198.51.100.7"


def test_a_wrong_edge_secret_is_not_believed():
    settings = make_settings(edge_shared_secret=EDGE, trusted_proxy_hops=1)
    request = build(
        settings,
        {
            EDGE_HEADER: "x" * 40,
            "x-real-ip": "198.51.100.7",
            "x-forwarded-for": "6.6.6.6, 203.0.113.9",
        },
    )
    assert client_ip(request) == "203.0.113.9"


def test_a_missing_edge_secret_header_is_not_believed():
    settings = make_settings(edge_shared_secret=EDGE)
    assert client_ip(build(settings, {"x-real-ip": "198.51.100.7"})) == PEER


def test_a_bad_real_ip_behind_a_valid_secret_is_ignored():
    settings = make_settings(edge_shared_secret=EDGE)
    request = build(settings, {EDGE_HEADER: EDGE, "x-real-ip": "a" * 500})
    assert client_ip(request) == PEER
