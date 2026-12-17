import asyncio
import uuid

import asyncpg
import pytest
from alembic import command
from sqlalchemy.engine import make_url

from app.db.models import Base
from tests.integration.conftest import alembic_config


def _dsn(url: str, database: str) -> str:
    u = make_url(url).set(drivername="postgresql", database=database)
    return u.render_as_string(hide_password=False)


@pytest.fixture
async def scratch_url(migrated_url):
    name = f"aidj_scratch_{uuid.uuid4().hex[:10]}"
    admin = await asyncpg.connect(_dsn(migrated_url, "postgres"))
    await admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield make_url(migrated_url).set(database=name).render_as_string(hide_password=False)
    finally:
        await admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await admin.close()


async def _alembic(fn, url, *args):
    await asyncio.to_thread(fn, alembic_config(url), *args)


async def _schema(url):
    conn = await asyncpg.connect(_dsn(url, make_url(url).database))
    try:
        rows = {}
        rows["tables"] = {
            r[0]
            for r in await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        }
        rows["indexes"] = {
            r[0]
            for r in await conn.fetch("SELECT indexname FROM pg_indexes WHERE schemaname='public'")
        }
        rows["constraints"] = {
            r[0]
            for r in await conn.fetch(
                "SELECT conname FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace "
                "WHERE n.nspname='public'"
            )
        }
        return rows
    finally:
        await conn.close()


async def test_upgrade_downgrade_upgrade_is_clean_and_repeatable(scratch_url):
    expected = {t.name for t in Base.metadata.tables.values()} | {"alembic_version"}

    await _alembic(command.upgrade, scratch_url, "head")
    first = await _schema(scratch_url)
    assert first["tables"] == expected

    await _alembic(command.downgrade, scratch_url, "base")
    empty = await _schema(scratch_url)
    assert empty["tables"] == {"alembic_version"}
    assert empty["indexes"] <= {"alembic_version_pkc"} and not (
        empty["constraints"] - {"alembic_version_pkc"}
    )

    await _alembic(command.upgrade, scratch_url, "head")
    assert await _schema(scratch_url) == first


async def test_the_migration_matches_the_models_with_no_drift(scratch_url):
    await _alembic(command.upgrade, scratch_url, "head")
    await _alembic(command.check, scratch_url)


async def test_there_is_exactly_one_head(scratch_url):
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(alembic_config(scratch_url))
    assert len(script.get_heads()) == 1


async def test_the_database_enforces_the_partial_indexes_after_migration(scratch_url):
    await _alembic(command.upgrade, scratch_url, "head")
    conn = await asyncpg.connect(_dsn(scratch_url, make_url(scratch_url).database))
    try:
        defs = {
            r["indexname"]: r["indexdef"]
            for r in await conn.fetch(
                "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname='public'"
            )
        }
    finally:
        await conn.close()
    assert "WHERE (lounge_role = 'host'::text)" in defs["uq_lounge_participants_one_host"]
    assert "WHERE (status = 'open'::text)" in defs["uq_soundclash_battles_one_open"]
    assert "WHERE (status = 'queued'::text)" in defs["uq_queue_entries_one_queued_track"]
    assert (
        "lower(email)" in defs["uq_users_email_lower"] and "UNIQUE" in defs["uq_users_email_lower"]
    )
