import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError

from app.db import models as m

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


@pytest.fixture
async def db(harness):
    async with harness.app.state.sessionmaker() as session:
        yield session


def _track(tid="t_1", **kw):
    base = dict(
        id=tid, title="T", artist="A", duration_seconds=100, bpm=120, camelot_key="8A",
        energy=0.5, valence=0.5,
    )  # fmt: skip
    return m.Track(**{**base, **kw})


def _user(email="a@example.com"):
    return m.User(email=email, password_hash="x", display_name="U")


async def _lounge(db, lid="lg_a", code="SP-AAAA", **kw):
    user = _user(f"{lid}@example.com")
    if await db.get(m.Track, "t_1") is None:
        db.add(_track())
    db.add(user)
    await db.flush()
    lounge = m.DjLounge(
        id=lid, host_user_id=user.id, invite_code=code, vibe_profile="v", seed_track_id="t_1", **kw
    )
    db.add(lounge)
    await db.flush()
    return lounge, user


async def rejects(db, *objects, constraint: str):
    with pytest.raises((IntegrityError, DataError)) as e:
        async with db.begin_nested():
            db.add_all(objects)
            await db.flush()
    assert constraint in str(e.value.orig), str(e.value.orig)


@pytest.mark.parametrize("key", ["0A", "13B", "8C", "8a", "", "08A", "A8", " 8A", "8A\n"])
async def test_track_rejects_invalid_camelot_keys(db, key):
    await rejects(db, _track(camelot_key=key), constraint="ck_tracks_camelot_key_valid")


@pytest.mark.parametrize("key", [f"{n}{x}" for n in range(1, 13) for x in "AB"])
async def test_track_accepts_all_24_keys(db, key):
    db.add(_track(camelot_key=key))
    await db.flush()


@pytest.mark.parametrize("bpm", [0, -1, 300.01, 999.99])
async def test_track_rejects_bad_bpm(db, bpm):
    await rejects(db, _track(bpm=bpm), constraint="ck_tracks_bpm_range")


@pytest.mark.parametrize("bpm", [0.01, 300])
async def test_track_accepts_bpm_boundaries(db, bpm):
    db.add(_track(bpm=bpm))
    await db.flush()


@pytest.mark.parametrize(
    ("field", "value"), [("energy", 1.01), ("energy", -0.01), ("valence", 1.5), ("valence", -1)]
)
async def test_track_rejects_out_of_range_energy_and_valence(db, field, value):
    await rejects(db, _track(**{field: value}), constraint=f"ck_tracks_{field}_range")


async def test_track_rejects_non_positive_duration(db):
    await rejects(db, _track(duration_seconds=0), constraint="ck_tracks_duration_positive")


async def test_timeline_event_rules(db):
    db.add(_track())
    await db.flush()
    await rejects(
        db,
        m.TrackTimelineEvent(
            id="e1", track_id="t_1", ts_seconds=-1, event_type="trivia", payload={}
        ),
        constraint="ck_track_timeline_events_ts_non_negative",
    )
    await rejects(
        db,
        m.TrackTimelineEvent(
            id="e2", track_id="t_1", ts_seconds=1, event_type="gossip", payload={}
        ),
        constraint="ck_track_timeline_events_event_type",
    )


async def test_deleting_a_track_removes_its_timeline(db):
    db.add(_track())
    db.add(
        m.TrackTimelineEvent(
            id="e1", track_id="t_1", ts_seconds=1, event_type="trivia", payload={"text": "x"}
        )
    )
    await db.flush()
    await db.execute(text("DELETE FROM tracks WHERE id = 't_1'"))
    assert (await db.execute(text("SELECT count(*) FROM track_timeline_events"))).scalar_one() == 0


async def test_email_is_unique_regardless_of_case(db):
    db.add(_user("Robin@Example.com"))
    await db.flush()
    await rejects(db, _user("robin@example.COM"), constraint="uq_users_email_lower")


async def test_user_role_must_be_known_and_name_must_fit(db):
    await rejects(
        db,
        m.User(email="a@x.io", password_hash="x", display_name="U", role="root"),
        constraint="ck_users_role",
    )
    await rejects(
        db,
        m.User(email="b@x.io", password_hash="x", display_name=""),
        constraint="ck_users_display_name_length",
    )
    await rejects(
        db,
        m.User(email="c@x.io", password_hash="x", display_name="x" * 41),
        constraint="ck_users_display_name_length",
    )


async def test_new_users_default_to_listener(db):
    u = _user()
    db.add(u)
    await db.flush()
    await db.refresh(u)
    assert u.role == "listener"


@pytest.mark.parametrize("tolerance", [0, 9, -1, 100])
async def test_lounge_tolerance_cannot_leave_one_to_eight(db, tolerance):
    with pytest.raises(IntegrityError) as e:
        await _lounge(db, bpm_tolerance_pct=tolerance)
    assert "ck_dj_lounges_bpm_tolerance_range" in str(e.value.orig)


@pytest.mark.parametrize("size", [0, 1, 51, 1000])
async def test_lounge_size_must_be_two_to_fifty(db, size):
    with pytest.raises(IntegrityError) as e:
        await _lounge(db, max_participants=size)
    assert "ck_dj_lounges_max_participants_range" in str(e.value.orig)


async def test_lounge_status_and_verbosity_are_closed_sets(db):
    with pytest.raises(IntegrityError) as e:
        await _lounge(db, status="paused")
    assert "ck_dj_lounges_status" in str(e.value.orig)
    await db.rollback()
    with pytest.raises(IntegrityError) as e:
        await _lounge(db, ai_verbosity="loud")
    assert "ck_dj_lounges_ai_verbosity" in str(e.value.orig)


async def test_a_lounge_cannot_end_before_it_starts(db):
    with pytest.raises(IntegrityError) as e:
        await _lounge(db, started_at=NOW, ended_at=NOW - timedelta(seconds=1))
    assert "ck_dj_lounges_ended_after_started" in str(e.value.orig)


async def test_invite_codes_are_unique(db):
    await _lounge(db, "lg_a", "SP-AAAA")
    host_id = (await db.execute(text("SELECT id FROM users"))).scalar_one()
    other = m.DjLounge(
        id="lg_b",
        host_user_id=host_id,
        invite_code="SP-AAAA",
        vibe_profile="v",
        seed_track_id="t_1",
    )
    await rejects(db, other, constraint="uq_dj_lounges_invite_code")


async def test_lounge_defaults(db):
    lounge, _ = await _lounge(db)
    await db.refresh(lounge)
    assert (lounge.status, lounge.max_participants, lounge.bpm_tolerance_pct) == (
        "scheduled",
        40,
        8,
    )
    assert lounge.soundclash_enabled and not lounge.locked and not lounge.segue_approval_required


async def test_only_one_host_per_lounge(db):
    lounge, host = await _lounge(db)
    second = _user("second@example.com")
    db.add_all(
        [second, m.LoungeParticipant(lounge_id=lounge.id, user_id=host.id, lounge_role="host")]
    )
    await db.flush()
    await rejects(
        db,
        m.LoungeParticipant(lounge_id=lounge.id, user_id=second.id, lounge_role="host"),
        constraint="uq_lounge_participants_one_host",
    )


async def test_many_listeners_and_co_djs_are_fine_and_a_user_joins_once(db):
    lounge, host = await _lounge(db)
    users = [_user(f"p{i}@example.com") for i in range(5)]
    db.add_all(users)
    await db.flush()
    db.add_all(
        [
            m.LoungeParticipant(
                lounge_id=lounge.id, user_id=u.id, lounge_role="co_dj" if i < 2 else "listener"
            )
            for i, u in enumerate(users)
        ]
    )
    await db.flush()
    await rejects(
        db,
        m.LoungeParticipant(lounge_id=lounge.id, user_id=users[0].id, lounge_role="listener"),
        constraint="pk_lounge_participants",
    )


async def test_a_track_can_be_queued_once_per_lounge_but_requeued_after_it_plays(db):
    lounge, _ = await _lounge(db)
    db.add(_track("t_2"))
    await db.flush()
    db.add(m.QueueEntry(lounge_id=lounge.id, track_id="t_2", position=1000))
    await db.flush()
    await rejects(
        db, m.QueueEntry(lounge_id=lounge.id, track_id="t_2", position=2000),
        constraint="uq_queue_entries_one_queued_track",
    )  # fmt: skip
    lounge, _ = await _lounge(db, "lg_b", "SP-BBBB")
    db.add(m.QueueEntry(lounge_id=lounge.id, track_id="t_2", position=1000, status="played"))
    db.add(m.QueueEntry(lounge_id=lounge.id, track_id="t_2", position=2000, status="queued"))
    await db.flush()


async def test_the_same_track_may_queue_in_two_lounges(db):
    a, _ = await _lounge(db, "lg_a", "SP-AAAA")
    b, _ = await _lounge(db, "lg_b", "SP-BBBB")
    db.add_all(
        [
            m.QueueEntry(lounge_id=a.id, track_id="t_1", position=1000),
            m.QueueEntry(lounge_id=b.id, track_id="t_1", position=1000),
        ]
    )
    await db.flush()


async def test_queue_entry_rules(db):
    lounge, _ = await _lounge(db)
    await rejects(
        db,
        m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1, vote_count=-1),
        constraint="ck_queue_entries_vote_count_non_negative",
    )
    await rejects(
        db,
        m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1, status="lost"),
        constraint="ck_queue_entries_status",
    )
    await rejects(
        db,
        m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1, source="magic"),
        constraint="ck_queue_entries_source",
    )


async def test_one_vote_per_user_per_entry(db):
    lounge, host = await _lounge(db)
    entry = m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1000)
    db.add(entry)
    await db.flush()
    db.add(m.QueueVote(queue_entry_id=entry.id, user_id=host.id))
    await db.flush()
    await rejects(
        db, m.QueueVote(queue_entry_id=entry.id, user_id=host.id), constraint="pk_queue_votes"
    )


async def test_deleting_an_entry_removes_its_votes(db):
    lounge, host = await _lounge(db)
    entry = m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1000)
    db.add(entry)
    await db.flush()
    db.add(m.QueueVote(queue_entry_id=entry.id, user_id=host.id))
    await db.flush()
    await db.execute(text("DELETE FROM queue_entries"))
    assert (await db.execute(text("SELECT count(*) FROM queue_votes"))).scalar_one() == 0


def _battle(lounge_id, status="open", **kw):
    return m.SoundclashBattle(
        lounge_id=lounge_id, opened_by="host", opened_at=NOW, closes_at=NOW + timedelta(seconds=45),
        status=status, **kw,
    )  # fmt: skip


async def test_only_one_open_battle_per_lounge(db):
    lounge, _ = await _lounge(db)
    db.add(_battle(lounge.id))
    await db.flush()
    await rejects(db, _battle(lounge.id), constraint="uq_soundclash_battles_one_open")


async def test_resolved_battles_do_not_block_a_new_one_and_need_a_winner(db):
    lounge, _ = await _lounge(db)
    await rejects(
        db,
        _battle(lounge.id, status="resolved"),
        constraint="ck_soundclash_battles_resolved_has_winner",
    )
    db.add_all(
        [
            _battle(lounge.id, "resolved", winning_track_id="t_1"),
            _battle(lounge.id, "resolved", winning_track_id="t_1"),
            _battle(lounge.id),
        ]
    )
    await db.flush()


async def test_battle_rules(db):
    lounge, _ = await _lounge(db)
    bad_close = m.SoundclashBattle(
        lounge_id=lounge.id, opened_by="host", opened_at=NOW, closes_at=NOW
    )
    await rejects(db, bad_close, constraint="ck_soundclash_battles_closes_after_opens")
    await rejects(
        db,
        _battle(lounge.id, tie_broken_by="coin"),
        constraint="ck_soundclash_battles_tie_broken_by",
    )
    await rejects(
        db,
        m.SoundclashBattle(
            lounge_id=lounge.id,
            opened_by="listener",
            opened_at=NOW,
            closes_at=NOW + timedelta(seconds=1),
        ),
        constraint="ck_soundclash_battles_opened_by",
    )


async def _battle_with_candidates(db, lounge, n=2):
    battle = _battle(lounge.id)
    db.add(battle)
    await db.flush()
    cands = []
    for i in range(n):
        db.add(_track(f"t_c{i}"))
        await db.flush()
        c = m.SoundclashCandidate(battle_id=battle.id, track_id=f"t_c{i}")
        db.add(c)
        cands.append(c)
    await db.flush()
    return battle, cands


async def test_a_track_appears_once_per_battle(db):
    lounge, _ = await _lounge(db)
    battle, _ = await _battle_with_candidates(db, lounge)
    await rejects(
        db,
        m.SoundclashCandidate(battle_id=battle.id, track_id="t_c0"),
        constraint="uq_soundclash_candidates_battle_id_track_id",
    )


async def test_one_changeable_vote_per_user_per_battle(db):
    lounge, host = await _lounge(db)
    battle, (a, b) = await _battle_with_candidates(db, lounge)
    db.add(m.SoundclashVote(battle_id=battle.id, user_id=host.id, candidate_id=a.id))
    await db.flush()
    await rejects(
        db,
        m.SoundclashVote(battle_id=battle.id, user_id=host.id, candidate_id=b.id),
        constraint="pk_soundclash_votes",
    )


async def test_a_vote_cannot_name_a_candidate_from_another_battle(db):
    lounge, host = await _lounge(db)
    battle1, (a, _) = await _battle_with_candidates(db, lounge)
    await db.execute(
        text("UPDATE soundclash_battles SET status='resolved', winning_track_id='t_1'")
    )
    lounge2, _ = await _lounge(db, "lg_b", "SP-BBBB")
    battle2 = _battle(lounge2.id)
    db.add(battle2)
    await db.flush()
    await rejects(
        db,
        m.SoundclashVote(battle_id=battle2.id, user_id=host.id, candidate_id=a.id),
        constraint="fk_soundclash_votes_battle_id_candidate_id_soundclash_c",
    )


async def test_candidate_vote_counts_cannot_go_negative(db):
    lounge, _ = await _lounge(db)
    battle, _ = await _battle_with_candidates(db, lounge, n=0)
    db.add(_track("t_x"))
    await db.flush()
    await rejects(
        db,
        m.SoundclashCandidate(battle_id=battle.id, track_id="t_x", vote_count=-1),
        constraint="ck_soundclash_candidates_vote_count_non_negative",
    )


async def test_queue_event_types_are_a_closed_set_that_includes_the_additions(db):
    lounge, _ = await _lounge(db)
    for good in ["vote", "energyVote", "reaction", "session", "sentimentTick", "moderation"]:
        db.add(m.QueueEvent(lounge_id=lounge.id, type=good, ts=1))
    await db.flush()
    await rejects(
        db,
        m.QueueEvent(lounge_id=lounge.id, type="mystery", ts=1),
        constraint="ck_queue_events_type",
    )


async def test_chat_message_rules(db):
    lounge, _ = await _lounge(db)
    ok = dict(lounge_id=lounge.id, msg_type="chat", body="hi")
    db.add(
        m.ChatMessage(
            **ok, sentiment_score=-1, sentiment_bucket="negative", source_events=["evt_5541"]
        )
    )
    await db.flush()
    await rejects(
        db,
        m.ChatMessage(lounge_id=lounge.id, msg_type="shout", body="x"),
        constraint="ck_chat_messages_msg_type",
    )
    await rejects(
        db, m.ChatMessage(**ok, sentiment_score=1.5), constraint="ck_chat_messages_sentiment_range"
    )
    await rejects(
        db,
        m.ChatMessage(**ok, sentiment_bucket="happy"),
        constraint="ck_chat_messages_sentiment_bucket",
    )


async def test_deleting_a_lounge_removes_its_children(db):
    lounge, host = await _lounge(db)
    db.add_all([
        m.LoungeParticipant(lounge_id=lounge.id, user_id=host.id, lounge_role="host"),
        m.QueueEntry(lounge_id=lounge.id, track_id="t_1", position=1000),
        m.ChatMessage(lounge_id=lounge.id, msg_type="chat", body="hi"),
        m.QueueEvent(lounge_id=lounge.id, type="join", ts=1),
    ])  # fmt: skip
    await db.flush()
    await db.execute(text("DELETE FROM dj_lounges"))
    for table in ("lounge_participants", "queue_entries", "chat_messages", "queue_events"):
        assert (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() == 0, table  # noqa: S608


async def test_refresh_tokens_cascade_with_the_user_and_hashes_are_unique(db):
    user = _user()
    db.add(user)
    await db.flush()
    db.add(m.RefreshToken(user_id=user.id, family_id=uuid.uuid4(), token_hash="h", expires_at=NOW))
    await db.flush()
    await rejects(
        db,
        m.RefreshToken(user_id=user.id, family_id=uuid.uuid4(), token_hash="h", expires_at=NOW),
        constraint="uq_refresh_tokens_token_hash",
    )
    await db.execute(text("DELETE FROM users"))
    assert (await db.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one() == 0
