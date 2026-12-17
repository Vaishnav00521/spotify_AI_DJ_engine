from __future__ import annotations

from sqlalchemy import func, select

from app.db.models import QueueEntry
from tests.fakes import FakeLLM, grounded

GOLDEN = {
    "currentTrackId": "t_2001",
    "currentTs": 198,
    "candidateTrackIds": ["t_2002", "t_2003", "t_2004"],
    "currentSentimentScore": 0.72,
}


def url(lounge) -> str:
    return f"/api/v1/lounges/{lounge.id}/ai/segue"


async def test_the_prd_example_picks_the_afterglow_run_and_explains_the_rejections(
    harness, gw, team
):
    gw.llm = FakeLLM(grounded("Night Drive hands over to Afterglow Run.", "evt_5561"))
    t = await team()
    r = await harness.client.post(url(t.lounge), json=GOLDEN, headers=t.codj.headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["selectedTrackId"] == "t_2003"
    reason = body["matchReason"]
    assert reason["bpmDeltaPct"] == 3.2
    assert reason["camelotRelation"] == "adjacent"
    assert reason["energyFit"] == 0.81
    assert reason["score"] == 0.82
    assert body["searchScope"] == "candidates" and body["noValidSegue"] is False
    rejected = {x["trackId"]: x for x in body["rejectedCandidates"]}
    assert rejected["t_2002"]["reason"] == "KEY_CLASH"
    assert "8A to 3B is not compatible" in rejected["t_2002"]["detail"]
    assert rejected["t_2004"]["reason"] == "BPM_OUT_OF_RANGE"
    assert "140 BPM is 12.9% from 124" in rejected["t_2004"]["detail"]
    assert body["generator"] == "claude" and body["sourceEvents"] == ["evt_5561"]
    assert body["transitionScript"] and body["generatedAt"]


async def test_without_a_credential_the_endpoint_still_answers_with_a_template(harness, gw, team):
    gw.llm = None
    t = await team()
    body = (await harness.client.post(url(t.lounge), json=GOLDEN, headers=t.host.headers)).json()
    assert body["selectedTrackId"] == "t_2003"
    assert body["generator"] == "template" and body["transitionScript"]


async def test_it_is_read_only_the_queue_and_the_room_are_untouched(harness, gw, team):
    t = await team()
    async with harness.app.state.sessionmaker() as s:
        before = await s.scalar(select(func.count()).select_from(QueueEntry))
    r = await harness.client.post(url(t.lounge), json=GOLDEN, headers=t.codj.headers)
    assert r.status_code == 200
    async with harness.app.state.sessionmaker() as s:
        after = await s.scalar(select(func.count()).select_from(QueueEntry))
    assert before == after
    assert gw.registry.get_loaded(t.lounge.id) is None


async def test_when_no_candidate_fits_the_search_widens_but_never_relaxes_the_rules(
    harness, gw, team
):
    t = await team()
    body = {**GOLDEN, "candidateTrackIds": ["t_2002", "t_2004"]}
    r = (await harness.client.post(url(t.lounge), json=body, headers=t.codj.headers)).json()
    assert r["noValidSegue"] is False and r["searchScope"] == "catalogue"
    assert r["selectedTrackId"] not in {"t_2002", "t_2004", "t_2001"}
    assert r["matchReason"]["bpmDeltaPct"] <= 8
    assert {x["trackId"] for x in r["rejectedCandidates"]} == {"t_2002", "t_2004"}


async def test_the_next_up_queue_is_searched_before_the_catalogue(harness, gw, team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    assert (await host.call("lounge.queue.add", {"trackId": "t_2022"}))["ok"]
    body = {**GOLDEN, "candidateTrackIds": ["t_2002", "t_2004"]}
    r = (await harness.client.post(url(t.lounge), json=body, headers=t.codj.headers)).json()
    assert r["searchScope"] == "next_up" and r["selectedTrackId"] == "t_2022"


async def test_a_tight_tolerance_can_leave_nothing_valid_and_says_so(harness, gw, team, island):
    t = await team(bpmTolerancePct=1)
    body = {
        "currentTrackId": island,
        "currentTs": 10,
        "candidateTrackIds": ["t_2003"],
        "currentSentimentScore": 0.5,
    }
    r = (await harness.client.post(url(t.lounge), json=body, headers=t.codj.headers)).json()
    assert r["noValidSegue"] is True and r["selectedTrackId"] is None
    assert r["matchReason"] is None and r["transitionScript"] is None
    assert r["rejectedCandidates"][0]["trackId"] == "t_2003"


async def test_bad_input_is_a_422_with_the_field_named(harness, gw, team):
    t = await team()

    async def bad(**change):
        r = await harness.client.post(
            url(t.lounge), json={**GOLDEN, **change}, headers=t.codj.headers
        )
        assert r.status_code == 422, (change, r.text)
        return r.json()["error"]["details"]["fields"]

    assert "currentTs" in await bad(currentTs=99999)
    assert "currentTs" in await bad(currentTs=-1)
    assert "currentSentimentScore" in await bad(currentSentimentScore=1.5)
    assert "currentSentimentScore" in await bad(currentSentimentScore="0.5")
    assert "candidateTrackIds" in await bad(candidateTrackIds=[])
    assert "candidateTrackIds" in await bad(candidateTrackIds=["t_2003", "t_2003"])
    assert "candidateTrackIds" in await bad(candidateTrackIds=["t_9999"])
    assert "currentTrackId" in await bad(currentTrackId="t_9999")
    assert "currentTrackId" in await bad(currentTrackId="'; DROP TABLE tracks;--")
    extra = await harness.client.post(
        url(t.lounge), json={**GOLDEN, "temperature": 1}, headers=t.codj.headers
    )
    assert extra.status_code == 422


async def test_only_a_co_dj_or_above_in_that_lounge_may_ask(harness, gw, team, make_user):
    t = await team()
    outsider = await make_user("outsider")
    ask = harness.client.post
    assert (await ask(url(t.lounge), json=GOLDEN)).status_code == 401
    assert (
        await ask(url(t.lounge), json=GOLDEN, headers=t.listeners[0].headers)
    ).status_code == 403
    assert (await ask(url(t.lounge), json=GOLDEN, headers=outsider.headers)).status_code == 403
    assert (await ask(url(t.lounge), json=GOLDEN, headers=t.codj.headers)).status_code == 200
    assert (await ask(url(t.lounge), json=GOLDEN, headers=t.host.headers)).status_code == 200


async def test_it_is_rate_limited_per_user(harness, gw, team):
    from app.auth.ratelimit import Limiters

    harness.app.state.limiters = Limiters(
        harness.settings.model_copy(update={"rate_limit_enabled": True})
    )
    t = await team()
    codes = [
        (await harness.client.post(url(t.lounge), json=GOLDEN, headers=t.codj.headers)).status_code
        for _ in range(22)
    ]
    assert codes[:20] == [200] * 20
    assert codes[20] == 429
    assert (
        await harness.client.post(url(t.lounge), json=GOLDEN, headers=t.host.headers)
    ).status_code == 200
