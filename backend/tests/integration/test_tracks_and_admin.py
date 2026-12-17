import base64

import pytest

TRACKS = "/api/v1/tracks"
ADMIN = "/api/v1/admin/tracks"


async def test_acoustic_profile_matches_the_prd_example_exactly(client, make_user, catalogue):
    user = await make_user()
    r = await client.get(f"{TRACKS}/t_2001/acoustic-profile", headers=user.headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"trackId", "title", "artist", "acoustic", "timeline"}
    assert body["trackId"] == "t_2001" and body["title"] == "Night Drive"
    assert body["acoustic"] == {"bpm": 124, "camelotKey": "8A", "energy": 0.78, "valence": 0.65}
    first = body["timeline"][0]
    assert first == {
        "id": "evt_5541",
        "ts": 12,
        "type": "sample_credit",
        "text": "Vocal chop sampled from a 1981 soul record.",
    }
    assert all(set(e) == {"id", "ts", "type", "text"} for e in body["timeline"])
    assert [e["ts"] for e in body["timeline"]] == sorted(e["ts"] for e in body["timeline"])


async def test_numbers_are_json_numbers_not_strings(client, make_user, catalogue):
    user = await make_user()
    body = (await client.get(f"{TRACKS}/t_2001", headers=user.headers)).json()
    for field in ("bpm", "energy", "valence"):
        assert isinstance(body["acoustic"][field], int | float), field
    assert isinstance(body["durationSeconds"], int)


async def test_unknown_track_is_404(client, make_user, catalogue):
    user = await make_user()
    for path in ("/t_9999", "/t_9999/acoustic-profile"):
        r = await client.get(TRACKS + path, headers=user.headers)
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


async def test_track_detail_adds_the_artist_bio(client, make_user, catalogue):
    user = await make_user()
    body = (await client.get(f"{TRACKS}/t_2001", headers=user.headers)).json()
    assert body["trackId"] == "t_2001" and "fictional" in body["artistBio"]
    assert body["audioAssetUrl"] is None


async def ids(client, user, **params):
    r = await client.get(TRACKS, params=params, headers=user.headers)
    assert r.status_code == 200, r.text
    return [t["trackId"] for t in r.json()["items"]], r.json()["nextCursor"]


async def test_list_defaults_and_paging_walks_every_track_exactly_once(
    client, make_user, catalogue
):
    user = await make_user()
    first, cursor = await ids(client, user)
    assert len(first) == 50 and cursor
    rest, cursor2 = await ids(client, user, cursor=cursor)
    assert cursor2 is None and len(first) + len(rest) == 60
    assert first + rest == sorted(first + rest) and len(set(first + rest)) == 60


async def test_limit_is_capped_at_100_and_must_be_positive(client, make_user, catalogue):
    user = await make_user()
    assert (
        await client.get(TRACKS, params={"limit": 101}, headers=user.headers)
    ).status_code == 422
    assert (await client.get(TRACKS, params={"limit": 0}, headers=user.headers)).status_code == 422
    got, _ = await ids(client, user, limit=100)
    assert len(got) == 60


async def test_filters_combine(client, make_user, catalogue):
    user = await make_user()
    got, _ = await ids(client, user, bpmMin=120, bpmMax=130, key=["8A", "9A"], energyMin=0.7)
    assert got
    for tid in got:
        t = (await client.get(f"{TRACKS}/{tid}", headers=user.headers)).json()["acoustic"]
        assert 120 <= t["bpm"] <= 130 and t["camelotKey"] in {"8A", "9A"} and t["energy"] >= 0.7


async def test_search_matches_title_or_artist_case_insensitively(client, make_user, catalogue):
    user = await make_user()
    got, _ = await ids(client, user, q="night drive")
    assert "t_2001" in got
    by_artist, _ = await ids(client, user, q="MARROW")
    assert {"t_2010", "t_2011", "t_2014"} <= set(by_artist)


async def test_search_treats_wildcards_as_text(client, make_user, catalogue):
    user = await make_user()
    for q in ("%", "_", "\\", "' OR 1=1 --"):
        got, _ = await ids(client, user, q=q)
        assert got == [], q


async def test_an_invalid_key_filter_is_a_validation_error(client, make_user, catalogue):
    user = await make_user()
    r = await client.get(TRACKS, params={"key": "8C"}, headers=user.headers)
    assert r.status_code == 422
    assert "not a valid Camelot key" in r.json()["error"]["details"]["fields"]["key"]


def _cursor(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@pytest.mark.parametrize(
    "cursor",
    ["!!!", _cursor(b"nope"), _cursor(b"t_1; DROP TABLE tracks"), _cursor(b"\xff\xfe")],
)
async def test_a_bad_cursor_is_400_not_500(client, make_user, catalogue, cursor):
    user = await make_user()
    r = await client.get(TRACKS, params={"cursor": cursor}, headers=user.headers)
    assert r.status_code == 400


GOOD = {
    "title": "Glass Harbour",
    "artist": "Nova Circuit",
    "durationSeconds": 128,
    "acoustic": {"bpm": 126, "camelotKey": "9B", "energy": 0.7, "valence": 0.6},
    "artistBio": "A fictional duo invented for this project.",
}


def with_acoustic(**overrides):
    return {**GOOD, "acoustic": {**GOOD["acoustic"], **overrides}}


async def test_admin_can_create_a_track_and_read_it_back(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.post(ADMIN, json=GOOD, headers=admin.headers)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["trackId"] == "t_2061" and created["acoustic"]["camelotKey"] == "9B"
    again = await client.get(f"{TRACKS}/t_2061/acoustic-profile", headers=admin.headers)
    assert again.status_code == 200 and again.json()["timeline"] == []


async def test_new_track_ids_do_not_repeat_under_concurrent_creates(client, make_user, catalogue):
    import asyncio

    admin = await make_user("boss", admin=True)
    rs = await asyncio.gather(
        *(client.post(ADMIN, json=GOOD, headers=admin.headers) for _ in range(6))
    )
    assert [r.status_code for r in rs] == [201] * 6
    assert len({r.json()["trackId"] for r in rs}) == 6


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"bpm": 0}, "acoustic.bpm", "bpm must be greater than 0"),
        ({"bpm": -5}, "acoustic.bpm", "bpm must be greater than 0"),
        ({"bpm": 301}, "acoustic.bpm", "bpm must be 300 or less"),
        (
            {"camelotKey": "8C"},
            "acoustic.camelotKey",
            "'8C' is not a valid Camelot key. Use 1A-12A or 1B-12B",
        ),
        (
            {"camelotKey": "13B"},
            "acoustic.camelotKey",
            "'13B' is not a valid Camelot key. Use 1A-12A or 1B-12B",
        ),
        (
            {"camelotKey": "8a"},
            "acoustic.camelotKey",
            "'8a' is not a valid Camelot key. Use 1A-12A or 1B-12B",
        ),
        ({"energy": 1.01}, "acoustic.energy", "energy must be between 0.0 and 1.0"),
        ({"energy": -0.01}, "acoustic.energy", "energy must be between 0.0 and 1.0"),
        ({"valence": 2}, "acoustic.valence", "valence must be between 0.0 and 1.0"),
    ],
)
async def test_each_acoustic_rule_has_its_documented_message(
    client, make_user, catalogue, overrides, field, message
):
    admin = await make_user("boss", admin=True)
    r = await client.post(ADMIN, json=with_acoustic(**overrides), headers=admin.headers)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["details"]["fields"][field] == message


@pytest.mark.parametrize(
    "overrides",
    [
        {"bpm": 300},
        {"bpm": 0.01},
        {"energy": 0},
        {"energy": 1},
        {"valence": 0},
        {"valence": 1},
        {"camelotKey": "12A"},
    ],
)
async def test_the_boundaries_themselves_are_accepted(client, make_user, catalogue, overrides):
    admin = await make_user("boss", admin=True)
    r = await client.post(ADMIN, json=with_acoustic(**overrides), headers=admin.headers)
    assert r.status_code == 201, r.text


async def test_all_failing_fields_are_reported_together(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.put(
        f"{ADMIN}/t_2001/acoustic-profile",
        json={"bpm": 0, "camelotKey": "8C", "energy": 1.5, "valence": -1},
        headers=admin.headers,
    )
    assert r.status_code == 422
    assert set(r.json()["error"]["details"]["fields"]) == {"bpm", "camelotKey", "energy", "valence"}


@pytest.mark.parametrize("bad", ["124", True, None, [124], float("nan")])
async def test_bpm_must_be_a_real_number(client, make_user, catalogue, bad):
    admin = await make_user("boss", admin=True)
    import json

    body = json.dumps(with_acoustic(bpm=bad), allow_nan=True)
    r = await client.post(
        ADMIN, content=body, headers={**admin.headers, "Content-Type": "application/json"}
    )
    assert r.status_code == 422, r.text


async def test_a_failed_update_changes_nothing(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    await client.put(
        f"{ADMIN}/t_2001/acoustic-profile",
        json={"bpm": 99, "camelotKey": "8C", "energy": 0.5, "valence": 0.5},
        headers=admin.headers,
    )
    after = (await client.get(f"{TRACKS}/t_2001", headers=admin.headers)).json()["acoustic"]
    assert after == {"bpm": 124, "camelotKey": "8A", "energy": 0.78, "valence": 0.65}


async def test_admin_can_replace_a_profile(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.put(
        f"{ADMIN}/t_2001/acoustic-profile",
        json={"bpm": 125.5, "camelotKey": "9A", "energy": 0.8, "valence": 0.7},
        headers=admin.headers,
    )
    assert r.status_code == 200
    assert r.json() == {"bpm": 125.5, "camelotKey": "9A", "energy": 0.8, "valence": 0.7}


async def test_unknown_fields_are_rejected(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.post(ADMIN, json={**GOOD, "id": "t_1"}, headers=admin.headers)
    assert r.status_code == 422 and "id" in r.json()["error"]["details"]["fields"]


async def test_text_fields_are_stored_as_plain_text(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    body = {
        **GOOD,
        "title": "<script>alert(1)</script>Safe",
        "artistBio": "<img src=x onerror=alert(1)>Bio",
    }
    r = await client.post(ADMIN, json=body, headers=admin.headers)
    assert r.status_code == 201
    assert r.json()["title"] == "Safe" and r.json()["artistBio"] == "Bio"


async def test_updating_an_unknown_track_is_404(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.put(
        f"{ADMIN}/t_9999/acoustic-profile",
        json=GOOD["acoustic"],
        headers=admin.headers,
    )
    assert r.status_code == 404


async def test_admin_can_add_a_note_and_it_appears_in_order(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    r = await client.post(
        f"{ADMIN}/t_2001/timeline",
        json={
            "ts": 45,
            "type": "trivia",
            "text": "The hi-hat pattern was recorded on a kitchen table.",
        },
        headers=admin.headers,
    )
    assert r.status_code == 201
    new = r.json()
    assert set(new) == {"id", "ts", "type", "text"} and new["id"].startswith("evt_")
    profile = (await client.get(f"{TRACKS}/t_2001/acoustic-profile", headers=admin.headers)).json()
    assert new in profile["timeline"]
    assert [e["ts"] for e in profile["timeline"]] == sorted(e["ts"] for e in profile["timeline"])


async def test_note_ids_are_unique(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    made = []
    for i in range(3):
        r = await client.post(
            f"{ADMIN}/t_2002/timeline",
            json={"ts": i, "type": "trivia", "text": f"note {i}"},
            headers=admin.headers,
        )
        made.append(r.json()["id"])
    assert len(set(made)) == 3


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"ts": -1, "type": "trivia", "text": "x"}, "ts"),
        ({"ts": 214, "type": "trivia", "text": "x"}, "ts"),
        ({"ts": 5, "type": "gossip", "text": "x"}, "type"),
        ({"ts": 5, "type": "trivia", "text": ""}, "text"),
        ({"ts": 5, "type": "trivia", "text": "<b></b>"}, "text"),
        ({"ts": 5, "type": "trivia", "text": "x" * 501}, "text"),
        ({"ts": "5", "type": "trivia", "text": "x"}, "ts"),
    ],
)
async def test_bad_notes_are_rejected(client, make_user, catalogue, body, field):
    admin = await make_user("boss", admin=True)
    r = await client.post(f"{ADMIN}/t_2001/timeline", json=body, headers=admin.headers)
    assert r.status_code == 422
    assert field in r.json()["error"]["details"]["fields"]


async def test_an_admin_edit_reaches_the_gateways_track_cache(harness, make_user, catalogue, gw):
    admin = await make_user("boss", admin=True)
    before = await gw.catalogue.get("t_2001")
    assert before is not None and str(before.facts.camelot_key) == "8A"
    r = await harness.client.put(
        f"{ADMIN}/t_2001/acoustic-profile",
        json={"bpm": 125.5, "camelotKey": "9A", "energy": 0.8, "valence": 0.7},
        headers=admin.headers,
    )
    assert r.status_code == 200
    after = gw.catalogue.cached("t_2001")
    assert after is not None and str(after.facts.camelot_key) == "9A"
    assert float(after.facts.bpm) == 125.5

    note = await harness.client.post(
        f"{ADMIN}/t_2001/timeline",
        json={"ts": 45, "type": "trivia", "text": "Fresh note for the DJ."},
        headers=admin.headers,
    )
    assert note.status_code == 201
    assert note.json()["id"] in {n.id for n in gw.catalogue.cached("t_2001").notes}

    created = await harness.client.post(ADMIN, json=GOOD, headers=admin.headers)
    assert created.status_code == 201, created.text
    assert gw.catalogue.cached(created.json()["trackId"]) is not None
