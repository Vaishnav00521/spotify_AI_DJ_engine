import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import Base, User
from app.main import create_app
from tests.conftest import make_settings

PASSWORD = "correct-horse-battery"


def alembic_config(url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def migrated_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; start the db service and export it")
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def app_settings(migrated_url: str) -> Settings:
    return make_settings(
        database_url=migrated_url,
        bcrypt_rounds=4,
        rate_limit_enabled=False,
        gateway_autotick=False,
    )


@dataclass
class Harness:
    client: httpx.AsyncClient
    app: object
    settings: Settings

    async def session(self) -> AsyncSession:
        return self.app.state.sessionmaker()  # type: ignore[attr-defined,no-any-return]


@pytest.fixture
async def harness(app_settings: Settings) -> AsyncIterator[Harness]:
    app = create_app(app_settings)
    async with app.state.engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield Harness(client, app, app_settings)
    await app.state.engine.dispose()


@pytest.fixture
def client(harness: Harness) -> httpx.AsyncClient:
    return harness.client


@dataclass
class Account:
    id: str
    email: str
    token: str
    headers: dict[str, str]


MakeUser = Callable[..., Awaitable[Account]]


@pytest.fixture
def make_user(harness: Harness) -> MakeUser:
    counter = 0

    async def _make(name: str = "user", admin: bool = False) -> Account:
        nonlocal counter
        counter += 1
        email = f"{name}{counter}@example.com"
        r = await harness.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "displayName": name.title()},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        if admin:
            async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
                user = await s.get(User, uuid.UUID(body["user"]["id"]))
                user.role = "admin"
                await s.commit()
        token = body["accessToken"]
        return Account(body["user"]["id"], email, token, {"Authorization": f"Bearer {token}"})

    return _make


@pytest.fixture
async def catalogue(harness: Harness) -> int:
    from pathlib import Path

    from scripts.seed import seed_catalogue

    async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        count = await seed_catalogue(s, Path("/nonexistent-media"))
        await s.commit()
    return count


@dataclass
class Lounge:
    id: str
    code: str
    host: Account


MakeLounge = Callable[..., Awaitable[Lounge]]


@pytest.fixture
def make_lounge(harness: Harness, make_user: MakeUser, catalogue: int) -> MakeLounge:
    async def _make(**settings: object) -> Lounge:
        host = await make_user("host")
        body = {"seedTrackId": "t_2001", "vibeProfile": "High-Energy EDM", **settings}
        r = await harness.client.post("/api/v1/lounges", json=body, headers=host.headers)
        assert r.status_code == 201, r.text
        return Lounge(r.json()["loungeId"], r.json()["inviteCode"], host)

    return _make


async def join(client: httpx.AsyncClient, lounge: Lounge, who: Account) -> httpx.Response:
    return await client.post(
        "/api/v1/lounges/join", json={"inviteCode": lounge.code}, headers=who.headers
    )


async def set_lounge_role(harness: Harness, lounge: Lounge, who: Account, role: str) -> None:
    from app.db.models import LoungeParticipant

    async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        row = await s.get(LoungeParticipant, (lounge.id, uuid.UUID(who.id)))
        row.lounge_role = role
        await s.commit()


@dataclass
class Team:
    lounge: Lounge
    host: Account
    codj: Account
    listeners: list[Account]


@pytest.fixture
def team(harness: Harness, make_lounge: MakeLounge, make_user: MakeUser):

    async def _build(**settings: object) -> Team:
        lounge = await make_lounge(**settings)
        codj = await make_user("codj")
        listeners = [await make_user("listener") for _ in range(3)]
        for who in (codj, *listeners):
            assert (await join(harness.client, lounge, who)).status_code == 200
        await set_lounge_role(harness, lounge, codj, "co_dj")
        return Team(lounge, lounge.host, codj, listeners)

    return _build


@pytest.fixture
async def island(harness: Harness, catalogue: int) -> str:
    from decimal import Decimal

    from app.db.models import Track

    async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        s.add(
            Track(
                id="t_9001",
                title="Island",
                artist="Nobody",
                duration_seconds=100,
                bpm=Decimal("299.99"),
                camelot_key="1A",
                energy=Decimal("0.5"),
                valence=Decimal("0.5"),
                artist_bio="",
            )
        )
        await s.commit()
    return "t_9001"
