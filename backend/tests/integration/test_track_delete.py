import httpx
import pytest
from sqlalchemy import select

from app.db.models import Interaction, Track, TrackTimelineEvent
from app.main import create_app
from tests.integration.test_gateway_playback import add, start

ADMIN = "/api/v1/admin/tracks"
TRACKS = "/api/v1/tracks"
OGG = b"OggS\x00\x02" + b"\x01" * 200
NEW = {
    "title": "Scratch Track",
    "artist": "Nobody",
    "durationSeconds": 100,
    "acoustic": {"bpm": 120, "camelotKey": "8A", "energy": 0.5, "valence": 0.5},
    "artistBio": "A fictional act.",
}


@pytest.fixture
async def world(harness, make_user, catalogue, tmp_path):
    media = tmp_path / "media"
    settings = harness.settings.model_copy(update={"media_dir": str(media)})
    app = create_app(settings)
    admin = await make_user("boss", admin=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:

        async def make_track():
            r = await client.post(ADMIN, json=NEW, headers=admin.headers)
            assert r.status_code == 201, r.text
            return r.json()["trackId"]

        yield type(
            "World",
            (),
            {
                "client": client,
                "app": app,
                "admin": admin,
                "media": media,
                "make_track": staticmethod(make_track),
                "delete": staticmethod(
                    lambda tid, who=admin: client.delete(f"{ADMIN}/{tid}", headers=who.headers)
                ),
            },
        )
    await app.state.engine.dispose()


async def test_an_unused_track_is_deleted_with_its_notes_and_audio(world):
    tid = await world.make_track()
    await world.client.post(
        f"{ADMIN}/{tid}/timeline",
        json={"ts": 5, "type": "trivia", "text": "A note."},
        headers=world.admin.headers,
    )
    up = await world.client.post(
        f"{ADMIN}/{tid}/audio",
        files={"file": ("a.ogg", OGG, "application/octet-stream")},
        headers=world.admin.headers,
    )
    assert up.status_code == 200
    assert (world.media / "tracks" / f"{tid}.ogg").exists()

    r = await world.delete(tid)
    assert r.status_code == 200, r.text
    assert r.json() == {"trackId": tid, "removedInteractions": 0}
    assert not (world.media / "tracks" / f"{tid}.ogg").exists()
    for path in (
        f"{TRACKS}/{tid}",
        f"{TRACKS}/{tid}/acoustic-profile",
        f"{TRACKS}/{tid}/compatible",
    ):
        assert (await world.client.get(path, headers=world.admin.headers)).status_code == 404
    listed = (await world.client.get(f"{TRACKS}?q=Scratch", headers=world.admin.headers)).json()
    assert listed["items"] == []
    async with world.app.state.sessionmaker() as s:
        assert await s.get(Track, tid) is None
        left = (
            (await s.execute(select(TrackTimelineEvent).where(TrackTimelineEvent.track_id == tid)))
            .scalars()
            .all()
        )
        assert left == []


async def test_its_cover_file_goes_with_it(world):
    tid = await world.make_track()
    up = await world.client.post(
        f"{ADMIN}/{tid}/cover",
        files={"file": ("c.png", b"\x89PNG\r\n\x1a\n" + b"\x01" * 50, "application/octet-stream")},
        headers=world.admin.headers,
    )
    assert up.status_code == 200
    assert (world.media / "covers" / f"{tid}.png").exists()
    assert (await world.delete(tid)).status_code == 200
    assert not (world.media / "covers" / f"{tid}.png").exists()


async def test_likes_and_listening_history_for_it_go_with_it(world, make_user):
    tid = await world.make_track()
    fan = await make_user("fan")
    await world.client.put(f"{TRACKS}/{tid}/like", headers=fan.headers)
    await world.client.put(f"{TRACKS}/{tid}/like", headers=world.admin.headers)
    r = await world.delete(tid)
    assert r.json()["removedInteractions"] == 2
    async with world.app.state.sessionmaker() as s:
        rows = (
            (await s.execute(select(Interaction).where(Interaction.track_id == tid)))
            .scalars()
            .all()
        )
    assert rows == []
    assert (await world.client.get("/api/v1/users/me/likes", headers=fan.headers)).json()[
        "items"
    ] == []


async def test_other_tracks_and_their_likes_are_untouched(world, make_user):
    keep, drop = await world.make_track(), await world.make_track()
    fan = await make_user("fan")
    await world.client.put(f"{TRACKS}/{keep}/like", headers=fan.headers)
    await world.delete(drop)
    liked = (await world.client.get("/api/v1/users/me/likes", headers=fan.headers)).json()["items"]
    assert [t["trackId"] for t in liked] == [keep]
    assert (await world.client.get(f"{TRACKS}/{keep}", headers=fan.headers)).status_code == 200


async def test_a_track_used_by_a_lounge_cannot_be_deleted_and_says_why(world, make_lounge):
    lounge = await make_lounge()
    r = await world.delete("t_2001")
    assert r.status_code == 409
    body = r.json()["error"]
    assert body["code"] == "TRACK_IN_USE"
    assert "Night Drive" in body["message"] and "1 lounge" in body["message"]
    assert lounge.id
    assert (
        await world.client.get(f"{TRACKS}/t_2001", headers=world.admin.headers)
    ).status_code == 200


async def test_several_lounges_are_counted_once_each(world, make_lounge):
    await make_lounge()
    await make_lounge()
    body = (await world.delete("t_2001")).json()["error"]
    assert "2 lounges" in body["message"]


async def test_a_track_in_a_running_lounges_queue_cannot_be_deleted(
    team, connect, harness, make_user
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    await add(host, "t_2003")
    admin = await make_user("boss2", admin=True)
    r = await harness.client.delete(f"{ADMIN}/t_2003", headers=admin.headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TRACK_IN_USE"
    assert "1 lounge" in r.json()["error"]["message"]
    still = await harness.client.get(f"{TRACKS}/t_2003", headers=admin.headers)
    assert still.status_code == 200


async def test_the_flush_of_a_running_lounge_is_not_broken_by_a_refused_delete(
    team, connect, harness, make_user, gw
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    await add(host, "t_2003")
    admin = await make_user("boss2", admin=True)
    await harness.client.delete(f"{ADMIN}/t_2003", headers=admin.headers)
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        assert await s.get(Track, "t_2003") is not None


async def test_only_an_admin_may_delete(world, make_user):
    tid = await world.make_track()
    listener = await make_user("plain")
    assert (await world.delete(tid, listener)).status_code == 403
    assert (await world.client.delete(f"{ADMIN}/{tid}")).status_code == 401
    assert (await world.client.get(f"{TRACKS}/{tid}", headers=listener.headers)).status_code == 200


async def test_deleting_an_unknown_track_is_a_404_and_twice_is_too(world):
    assert (await world.delete("t_9999")).status_code == 404
    tid = await world.make_track()
    assert (await world.delete(tid)).status_code == 200
    again = await world.delete(tid)
    assert again.status_code == 404 and again.json()["error"]["code"] == "NOT_FOUND"


async def test_the_running_server_forgets_a_deleted_track(world):
    tid = await world.make_track()
    catalogue = world.app.state.gateway.catalogue
    assert await catalogue.get(tid) is not None
    await world.delete(tid)
    assert catalogue.cached(tid) is None
    assert all(f.id != tid for f in catalogue.all_facts())


async def test_deleting_does_not_break_suggestions(world, make_user):
    tid = await world.make_track()
    me = await make_user("viewer")
    await world.delete(tid)
    r = await world.client.get("/api/v1/recommendations/me", headers=me.headers)
    assert r.status_code == 200
    assert tid not in {i["trackId"] for i in r.json()["items"]}
