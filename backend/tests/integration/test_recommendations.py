import uuid

from app.db.models import Interaction
from app.recommender import synthetic
from scripts.recommender_eval import load_catalogue

ITEMS, LABELS = load_catalogue()
DURATIONS = {i.id: i.duration_seconds for i in ITEMS}


async def fill(harness, accounts):
    plays = synthetic.generate(LABELS, DURATIONS, users=len(accounts))
    ids = {i: uuid.UUID(a.id) for i, a in enumerate(accounts)}
    async with harness.app.state.sessionmaker() as s:
        s.add_all(
            Interaction(
                user_id=ids[p.user],
                track_id=p.track_id,
                played_seconds=p.played_seconds,
                completed=p.completed,
                liked=p.liked,
                co_listened_with=[ids[c] for c in p.co_listened_with],
            )
            for p in plays
        )
        await s.commit()
    return plays


async def recs(harness, who, **params):
    return await harness.client.get(
        "/api/v1/recommendations/me", params=params, headers=who.headers
    )


async def test_a_newcomer_gets_popular_tracks_and_the_content_only_label(
    harness, catalogue, make_user
):
    crowd = [await make_user("crowd") for _ in range(10)]
    await fill(harness, crowd)
    newcomer = await make_user("new")
    r = await recs(harness, newcomer)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["strategy"] == "content_only" and body["modelVersion"].endswith("Z")
    assert len(body["items"]) == 10
    assert {i["reason"]["type"] for i in body["items"]} == {"popular"}
    assert body["items"][0].keys() == {"trackId", "title", "artist", "score", "reason"}


async def test_someone_with_history_gets_hybrid_picks_they_have_not_finished(
    harness, catalogue, make_user
):
    crowd = [await make_user("crowd") for _ in range(10)]
    plays = await fill(harness, crowd)
    body = (await recs(harness, crowd[0], limit=8)).json()
    assert body["strategy"] == "hybrid" and len(body["items"]) == 8
    finished = {p.track_id for p in plays if p.user == 0 and (p.completed or p.liked)}
    got = [i["trackId"] for i in body["items"]]
    assert not set(got) & finished and len(set(got)) == 8
    assert {i["reason"]["type"] for i in body["items"]} <= {"similar_to", "co_listeners"}
    similar = next(i for i in body["items"] if i["reason"]["type"] == "similar_to")
    assert similar["reason"]["text"].startswith("Similar tempo and key to ")
    scores = [i["score"] for i in body["items"]]
    assert scores == sorted(scores, reverse=True)


async def test_new_listening_counts_straight_away_for_the_person_who_did_it(
    harness, catalogue, make_user
):
    crowd = [await make_user("crowd") for _ in range(10)]
    await fill(harness, crowd)
    me = await make_user("me")
    assert (await recs(harness, me)).json()["strategy"] == "content_only"
    async with harness.app.state.sessionmaker() as s:
        for track in ("t_2001", "t_2003", "t_2016"):
            s.add(
                Interaction(
                    user_id=uuid.UUID(me.id),
                    track_id=track,
                    played_seconds=100,
                    completed=True,
                    liked=False,
                    co_listened_with=[],
                )
            )
        await s.commit()
    body = (await recs(harness, me)).json()
    assert body["strategy"] == "hybrid"
    assert not {"t_2001", "t_2003", "t_2016"} & {i["trackId"] for i in body["items"]}


async def test_limit_is_bounded_and_the_route_needs_a_login(harness, catalogue, make_user):
    me = await make_user("me")
    assert (await recs(harness, me, limit=0)).status_code == 422
    assert (await recs(harness, me, limit=51)).status_code == 422
    assert (await recs(harness, me, limit=1)).status_code == 200
    assert (await harness.client.get("/api/v1/recommendations/me")).status_code == 401


async def test_an_admin_can_retrain_and_the_new_model_replaces_the_old_one(
    harness, catalogue, make_user, monkeypatch
):
    import threading

    from app.recommender import service as service_module

    admin = await make_user("boss", admin=True)
    service = harness.app.state.recommender
    await recs(harness, admin)
    before = service.current
    release = threading.Event()
    real = service_module.Model

    def slow(*args, **kwargs):
        release.wait(timeout=5)
        return real(*args, **kwargs)

    monkeypatch.setattr(service_module, "Model", slow)
    r = await harness.client.post("/api/v1/admin/recommender/retrain", headers=admin.headers)
    assert r.status_code == 202 and r.json() == {"status": "started"}
    again = await harness.client.post("/api/v1/admin/recommender/retrain", headers=admin.headers)
    assert again.status_code == 202 and again.json() == {"status": "already_running"}
    assert service.current is before
    assert (await recs(harness, admin)).status_code == 200
    release.set()
    await service._training
    assert service.current is not before and service.current.model is not before.model
    assert (await recs(harness, admin)).status_code == 200


async def test_only_an_admin_may_retrain(harness, catalogue, make_user, make_lounge):
    user = await make_user("plain")
    r = await harness.client.post("/api/v1/admin/recommender/retrain", headers=user.headers)
    assert r.status_code == 403
    assert (await harness.client.post("/api/v1/admin/recommender/retrain")).status_code == 401


async def test_training_runs_off_the_event_loop(harness, catalogue, make_user, monkeypatch):
    import asyncio
    import threading

    from app.recommender import service as service_module

    seen = {}
    real = service_module.Model

    def spy(*args, **kwargs):
        seen["thread"] = threading.current_thread() is threading.main_thread()
        return real(*args, **kwargs)

    monkeypatch.setattr(service_module, "Model", spy)
    admin = await make_user("boss", admin=True)
    await harness.client.post("/api/v1/admin/recommender/retrain", headers=admin.headers)
    await harness.app.state.recommender._training
    assert seen["thread"] is False
    assert asyncio.get_running_loop().is_running()


async def test_the_dashboard_taste_profile_comes_from_the_listening_rows(
    harness, catalogue, make_user
):
    me = await make_user("me")
    empty = (await harness.client.get("/api/v1/users/me/dashboard", headers=me.headers)).json()
    assert empty["tasteProfile"] is None
    async with harness.app.state.sessionmaker() as s:
        for track, completed in (("t_2001", True), ("t_2003", True), ("t_2016", False)):
            s.add(
                Interaction(
                    user_id=uuid.UUID(me.id),
                    track_id=track,
                    played_seconds=200 if completed else 20,
                    completed=completed,
                    liked=track == "t_2001",
                    co_listened_with=[],
                )
            )
        await s.commit()
    profile = (await harness.client.get("/api/v1/users/me/dashboard", headers=me.headers)).json()[
        "tasteProfile"
    ]
    assert profile["sampleSize"] == 3
    low, mid, high = (profile["bpmRange"][k] for k in ("min", "median", "max"))
    assert 124 <= low <= mid <= high <= 128
    assert {k["camelotKey"] for k in profile["topKeys"]} <= {"8A", "9A"}
    assert abs(sum(k["share"] for k in profile["topKeys"]) - 1.0) < 0.02
    assert 0 < profile["avgEnergy"] < 1 and 0 < profile["avgValence"] < 1
