from __future__ import annotations

import pytest

from tests.integration.conftest import (  # noqa: F401
    PASSWORD,
    Account,
    Lounge,
    Team,
    app_settings,
    catalogue,
    client,
    clock,
    connect,
    gw,
    harness,
    island,
    join,
    make_lounge,
    make_user,
    migrated_url,
    owner_url,
    set_lounge_role,
    team,
)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "security: exploit and negative tests from the security audit"
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "tests/security" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.security)
