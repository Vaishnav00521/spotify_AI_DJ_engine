import asyncio
import uuid

import pytest
from sqlalchemy import event, func, select

from app.db.models import QueueEntry, QueueEvent, QueueVote
from app.gateway.locking import LockViolation, hold_lock
from app.persistence.batch_writer import BatchWriter, DirtyRows, EntryRow, LogEvent


class StubSource:
    def __init__(self):
        self.pending: list[DirtyRows] = []
        self.restored: list[list[DirtyRows]] = []

    def take_dirty(self):
        taken, self.pending = self.pending, []
        return taken

    def restore_dirty(self, dirty):
        self.restored.append(dirty)
        self.pending = dirty + self.pending


def counter(harness):
    sent: list[str] = []

    @event.listens_for(harness.app.state.engine.sync_engine, "before_cursor_execute")
    def _count(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
            sent.append(statement.split()[0].upper() + " " + statement.split()[2])

    return sent


def vote_event(lounge_id, n):
    return LogEvent(lounge_id, "vote", 1_700_000_000_000 + n, {"entryId": "e", "on": n % 2 == 0})


async def count(harness, model):
    async with harness.app.state.sessionmaker() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


async def test_a_thousand_votes_cost_a_bounded_number_of_writes(harness, make_lounge):
    lounge = await make_lounge()
    sent = counter(harness)
    writer = BatchWriter(harness.app.state.sessionmaker, max_batch=50)
    for n in range(1000):
        writer.append(vote_event(lounge.id, n))
    assert writer.depth == 1000
    assert await writer.flush() == 1000
    assert await count(harness, QueueEvent) == 1000
    inserts = [s for s in sent if s.startswith("INSERT")]
    assert len(inserts) == 20
    assert len(sent) <= 20


async def test_votes_become_a_few_row_writes_not_one_per_vote(harness, make_lounge, make_user):
    lounge = await make_lounge()
    voters = [await make_user("v") for _ in range(3)]
    source = StubSource()
    writer = BatchWriter(harness.app.state.sessionmaker)
    writer.attach(source)

    def row(i, votes, status="queued"):
        return EntryRow(
            str(uuid.uuid4()),
            lounge.id,
            f"t_{2001 + i}",
            (i + 1) * 1000,
            False,
            "user",
            lounge.host.id,
            status,
            tuple(v.id for v in votes),
        )

    rows = [row(0, voters), row(1, voters[:2]), row(2, voters[:1])]
    source.pending = [DirtyRows(lounge.id, tuple(rows))]
    sent = counter(harness)
    await writer.flush()
    assert await count(harness, QueueEntry) == 3
    assert await count(harness, QueueVote) == 6
    assert len(sent) <= 4

    changed = [
        EntryRow(rows[0].id, lounge.id, "t_2001", 1000, True, "user", lounge.host.id, "queued", ()),
    ]
    source.pending = [DirtyRows(lounge.id, tuple(changed))]
    await writer.flush()
    async with harness.app.state.sessionmaker() as s:
        entry = await s.get(QueueEntry, uuid.UUID(rows[0].id))
        assert entry.pinned is True and entry.vote_count == 0
    assert await count(harness, QueueVote) == 3


async def test_a_track_removed_and_queued_again_in_one_flush_does_not_collide(harness, make_lounge):
    lounge = await make_lounge()
    source = StubSource()
    writer = BatchWriter(harness.app.state.sessionmaker)
    writer.attach(source)
    old, new = str(uuid.uuid4()), str(uuid.uuid4())
    source.pending = [
        DirtyRows(
            lounge.id,
            (
                EntryRow(new, lounge.id, "t_2002", 2000, False, "user", None, "queued"),
                EntryRow(old, lounge.id, "t_2002", 1000, False, "user", None, "removed"),
            ),
        )
    ]
    await writer.flush()
    assert await count(harness, QueueEntry) == 2


async def test_a_failed_flush_loses_nothing_and_a_retry_does_not_duplicate(harness, make_lounge):
    lounge = await make_lounge()
    real = harness.app.state.sessionmaker
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("database went away")
        return real()

    source = StubSource()
    writer = BatchWriter(flaky)
    writer.attach(source)
    source.pending = [DirtyRows(lounge.id, ())]
    for n in range(7):
        writer.append(vote_event(lounge.id, n))

    with pytest.raises(ConnectionError):
        await writer.flush()
    assert writer.depth == 7 and writer.failures == 1
    assert len(source.restored) == 1

    assert await writer.flush() == 7
    assert await count(harness, QueueEvent) == 7
    assert writer.depth == 0


async def test_retrying_the_same_event_ids_never_duplicates_rows(harness, make_lounge):
    lounge = await make_lounge()
    writer = BatchWriter(harness.app.state.sessionmaker)
    events = [vote_event(lounge.id, n) for n in range(5)]
    for e in events:
        writer.append(e)
    await writer.flush()
    for e in events:
        writer.append(e)
    await writer.flush()
    assert await count(harness, QueueEvent) == 5


async def test_the_buffer_is_bounded_and_says_so(harness):
    writer = BatchWriter(harness.app.state.sessionmaker, max_buffer=10)
    for n in range(25):
        writer.append(vote_event("lg_x", n))
    assert writer.depth == 10 and writer.dropped == 15


async def test_the_background_loop_flushes_on_its_own_and_stop_flushes_the_rest(
    harness, make_lounge
):
    lounge = await make_lounge()
    writer = BatchWriter(harness.app.state.sessionmaker, flush_interval=0.05)
    writer.start()
    writer.append(vote_event(lounge.id, 1))
    await asyncio.sleep(0.3)
    assert await count(harness, QueueEvent) == 1
    writer.append(vote_event(lounge.id, 2))
    await writer.stop()
    assert await count(harness, QueueEvent) == 2


async def test_a_full_batch_does_not_wait_for_the_timer(harness, make_lounge):
    lounge = await make_lounge()
    writer = BatchWriter(harness.app.state.sessionmaker, flush_interval=30, max_batch=50)
    writer.start()
    for n in range(50):
        writer.append(vote_event(lounge.id, n))
    await asyncio.sleep(0.5)
    assert await count(harness, QueueEvent) == 50
    await writer.stop()


async def test_io_while_holding_a_room_lock_is_refused(harness):
    writer = BatchWriter(harness.app.state.sessionmaker)
    writer.append(vote_event("lg_x", 1))
    async with hold_lock(asyncio.Lock(), "lg_x"):
        with pytest.raises(LockViolation):
            await writer.flush()
    assert writer.depth == 1
