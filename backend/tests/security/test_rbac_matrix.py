from __future__ import annotations

import os
from pathlib import Path

from app.gateway.events import EVENT_PERMISSIONS
from tests.integration.conftest import Account, set_lounge_role
from tests.integration.test_gateway_playback import start

EVIDENCE = Path(os.environ.get("SECURITY_EVIDENCE_DIR", "security_evidence"))
ROLES = ["anonymous", "outsider", "listener", "co_dj", "host", "admin"]
RANK = {"public": 0, "user": 1, "member": 2, "co_dj": 3, "host": 4, "admin": 5}
ROLE_LEVEL = {"anonymous": 0, "outsider": 1, "listener": 2, "co_dj": 3, "host": 4, "admin": 5}

REST_ROWS = [
    ("GET", "/health", "public"),
    ("GET", "/health/live", "public"),
    ("GET", "/health/gateway", "public"),
    ("GET", "/users/me", "user"),
    ("PATCH", "/users/me", "user"),
    ("GET", "/users/me/likes", "user"),
    ("GET", "/users/me/dashboard", "user"),
    ("GET", "/recommendations/me", "user"),
    ("GET", "/tracks", "user"),
    ("GET", "/tracks/{T}", "user"),
    ("GET", "/tracks/{T}/compatible", "user"),
    ("GET", "/tracks/{T}/acoustic-profile", "user"),
    ("PUT", "/tracks/{T}/like", "user"),
    ("DELETE", "/tracks/{T}/like", "user"),
    ("POST", "/lounges", "user"),
    ("POST", "/lounges/join", "user"),
    ("GET", "/lounges/{L}", "member"),
    ("GET", "/lounges/{L}/queue", "member"),
    ("GET", "/lounges/{L}/chat", "member"),
    ("GET", "/analytics/lounges/{L}", "member"),
    ("POST", "/lounges/{L}/ai/ask", "member"),
    ("POST", "/lounges/{L}/ai/segue", "co_dj"),
    ("PATCH", "/lounges/{L}/settings", "host"),
    ("POST", "/lounges/{L}/start", "host"),
    ("POST", "/lounges/{L}/end", "host"),
    ("POST", "/admin/tracks", "admin"),
    ("DELETE", "/admin/tracks/{T}", "admin"),
    ("PUT", "/admin/tracks/{T}/acoustic-profile", "admin"),
    ("POST", "/admin/tracks/{T}/timeline", "admin"),
    ("POST", "/admin/tracks/{T}/audio", "admin"),
    ("POST", "/admin/tracks/{T}/cover", "admin"),
    ("DELETE", "/admin/tracks/{T}/cover", "admin"),
    ("POST", "/admin/recommender/retrain", "admin"),
    ("POST", "/admin/password-resets", "admin"),
]


def expected_allowed(minimum: str, role: str) -> bool:
    if minimum == "public":
        return True
    return ROLE_LEVEL[role] >= RANK[minimum]


async def people(make_user) -> dict[str, Account]:
    return {
        "outsider": await make_user("outsider"),
        "listener": await make_user("listener"),
        "co_dj": await make_user("codj"),
        "host": await make_user("host"),
        "admin": await make_user("boss", admin=True),
    }


async def fresh_lounge(harness, who: dict[str, Account]) -> str:
    r = await harness.client.post(
        "/api/v1/lounges",
        json={"seedTrackId": "t_2001", "vibeProfile": "Matrix"},
        headers=who["host"].headers,
    )
    assert r.status_code == 201, r.text
    lounge_id, code = r.json()["loungeId"], r.json()["inviteCode"]
    for role in ("listener", "co_dj"):
        j = await harness.client.post(
            "/api/v1/lounges/join", json={"inviteCode": code}, headers=who[role].headers
        )
        assert j.status_code == 200, j.text
    from tests.integration.conftest import Lounge

    await set_lounge_role(harness, Lounge(lounge_id, code, who["host"]), who["co_dj"], "co_dj")
    return lounge_id


def write(name: str, lines: list[str]) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


async def test_rest_matrix_matches_the_expected_access_table(harness, make_user, catalogue):
    who = await people(make_user)
    mismatches: list[str] = []
    table = [
        "| Route | Needs | " + " | ".join(ROLES) + " |",
        "|---|---|" + "---|" * len(ROLES),
    ]
    for method, template, minimum in REST_ROWS:
        lounge_id = await fresh_lounge(harness, who)
        path = "/api/v1" + template.replace("{L}", lounge_id).replace("{T}", "t_2001")
        cells = []
        for role in ROLES:
            headers = {} if role == "anonymous" else who[role].headers
            r = await harness.client.request(method, path, json={}, headers=headers)
            allowed = r.status_code not in (401, 403)
            want = expected_allowed(minimum, role)
            mark = "allow" if allowed else "deny"
            if allowed != want:
                mismatches.append(
                    f"{method} {template} as {role}: {r.status_code}, "
                    f"want {'allow' if want else 'deny'}"
                )
                mark += " **MISMATCH**"
            cells.append(f"{mark} {r.status_code}")
        table.append(f"| `{method} {template}` | {minimum} | " + " | ".join(cells) + " |")
    write("rbac_rest.md", table)
    assert not mismatches, mismatches


WS_EVENTS = {
    "lounge.sync.ping": ("listener", lambda v, t: {"clientSentAt": 1}, True),
    "lounge.auth.refresh": ("listener", lambda v, t: {"accessToken": t}, True),
    "lounge.queue.vote": ("listener", lambda v, t: {"entryId": "e_none"}, True),
    "lounge.queue.add": ("co_dj", lambda v, t: {"trackId": "t_2002"}, True),
    "lounge.queue.promote": ("co_dj", lambda v, t: {"entryId": "e_none"}, True),
    "lounge.queue.remove": ("co_dj", lambda v, t: {"entryId": "e_none"}, True),
    "lounge.segue.approve": ("co_dj", lambda v, t: {"selectedTrackId": "t_2002"}, True),
    "lounge.segue.reject": ("co_dj", lambda v, t: {"selectedTrackId": "t_2002"}, True),
    "lounge.chat.send": ("listener", lambda v, t: {"body": "hello"}, True),
    "lounge.chat.typing": ("listener", lambda v, t: {"isTyping": True}, True),
    "lounge.chat.react": ("listener", lambda v, t: {"messageId": "m_none", "emoji": "🔥"}, True),
    "lounge.energy.vote": ("listener", lambda v, t: {"direction": "up"}, True),
    "lounge.track.like": ("listener", lambda v, t: {"trackId": "t_2001", "liked": True}, True),
    "lounge.soundclash.submit": ("listener", lambda v, t: {"trackId": "t_2002"}, True),
    "lounge.soundclash.vote": (
        "listener",
        lambda v, t: {"battleId": "b_none", "trackId": "t_2002"},
        True,
    ),
    "lounge.soundclash.open": ("co_dj", lambda v, t: {"durationSeconds": 30}, True),
    "lounge.soundclash.force_resolve": ("co_dj", lambda v, t: {"battleId": "b_none"}, True),
    "lounge.soundclash.tiebreak": (
        "host",
        lambda v, t: {"battleId": "b_none", "trackId": "t_2002"},
        True,
    ),
    "lounge.ai.ask": ("listener", lambda v, t: {"question": "what is the tempo"}, True),
    "lounge.mod.mute": ("host", lambda v, t: {"userId": v, "muted": False}, True),
    "lounge.mod.remove": ("host", lambda v, t: {"userId": v}, False),
    "lounge.mod.lock": ("host", lambda v, t: {"locked": False}, True),
    "lounge.mod.transfer_host": ("host", lambda v, t: {"userId": v}, False),
    "lounge.mod.set_co_dj": ("host", lambda v, t: {"userId": v, "isCoDj": False}, True),
}


def test_the_ws_table_covers_every_client_event():
    assert set(WS_EVENTS) == set(EVENT_PERMISSIONS)
    assert {e: v[0] for e, v in WS_EVENTS.items()} == EVENT_PERMISSIONS


async def test_ws_matrix_matches_the_expected_access_table(team, connect, harness, gw, make_user):
    t = await team()
    admin = await make_user("boss", admin=True)
    await start(harness, t)
    victim = t.listeners[1]
    sockets = {
        "listener": (await connect(t.lounge, t.listeners[0]), t.listeners[0]),
        "co_dj": (await connect(t.lounge, t.codj), t.codj),
        "host": (await connect(t.lounge, t.host), t.host),
        "admin": (await connect(t.lounge, admin), admin),
    }
    await connect(t.lounge, victim)
    mismatches: list[str] = []
    table = ["| Event | Needs | listener | co_dj | host | admin |", "|---|---|---|---|---|---|"]
    for event, (minimum, payload, repeatable) in WS_EVENTS.items():
        cells = []
        for role in ("listener", "co_dj", "host", "admin"):
            want = ROLE_LEVEL[role] >= RANK[minimum if minimum != "listener" else "member"]
            if not want or repeatable or role == "host":
                client, acct = sockets[role]
                answer = await client.call(event, payload(victim.id, acct.token))
                allowed = answer.get("code") != "FORBIDDEN"
                mark = "allow" if allowed else "deny"
                if allowed != want:
                    mismatches.append(f"{event} as {role}: {answer}")
                    mark += " **MISMATCH**"
                cells.append(mark)
            else:
                cells.append("not probed (would change the host)")
        table.append(f"| `{event}` | {minimum} | " + " | ".join(cells) + " |")
    outsider = await make_user("outsider")
    denied = await connect(t.lounge, outsider)
    anon = await connect(t.lounge, type("A", (), {"token": "", "id": ""})())
    bad = await connect(t.lounge, type("A", (), {"token": "x.y.z", "id": ""})())
    table += [
        "",
        "| Handshake | Result |",
        "|---|---|",
        f"| authenticated, not a member | closed {denied.closed} |",
        f"| no token | closed {anon.closed} |",
        f"| malformed token | closed {bad.closed} |",
    ]
    write("rbac_ws.md", table)
    assert denied.closed and denied.closed[0] == 4403
    assert anon.closed and anon.closed[0] == 4401
    assert bad.closed and bad.closed[0] == 4401
    assert not mismatches, mismatches
