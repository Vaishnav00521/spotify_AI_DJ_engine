from __future__ import annotations

import asyncio
import os
import sys
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from scripts.live_room_check import API, Tab

ROLES = ("listener", "co_dj", "host", "admin")
RANK = {r: i for i, r in enumerate(ROLES)}
ACCOUNTS = {
    "listener": ("listener@example.com", "SEED_LISTENER_PASSWORD"),
    "co_dj": ("codj@example.com", "SEED_CODJ_PASSWORD"),
    "host": ("host@example.com", "SEED_HOST_PASSWORD"),
    "admin": ("admin@example.com", "SEED_ADMIN_PASSWORD"),
}
GHOST_USER = str(uuid.uuid4())
NO_TRACK = "t_999999"
NO_ENTRY = "00000000-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class Action:
    name: str
    minimum: str
    kind: str
    event: str = ""
    payload: dict[str, Any] | None = None
    method: str = ""
    path: str = ""
    json: dict[str, Any] | None = None
    scope: str = "lounge"


WS_ACTIONS = [
    Action("chat", "listener", "ws", "lounge.chat.send", {"body": "rbac check"}),
    Action("react", "listener", "ws", "lounge.chat.react", {"messageId": "none", "emoji": "🔥"}),
    Action("energy vote", "listener", "ws", "lounge.energy.vote", {"direction": "up"}),
    Action("queue vote", "listener", "ws", "lounge.queue.vote", {"entryId": NO_ENTRY}),
    Action("like", "listener", "ws", "lounge.track.like", {"trackId": NO_TRACK, "liked": True}),
    Action("ask the AI", "listener", "ws", "lounge.ai.ask", {"question": "What is a riser?"}),
    Action(
        "soundclash submit", "listener", "ws", "lounge.soundclash.submit", {"trackId": NO_TRACK}
    ),
    Action(
        "soundclash vote",
        "listener",
        "ws",
        "lounge.soundclash.vote",
        {"battleId": "none", "trackId": NO_TRACK},
    ),
    Action("queue add", "co_dj", "ws", "lounge.queue.add", {"trackId": NO_TRACK}),
    Action("queue promote", "co_dj", "ws", "lounge.queue.promote", {"entryId": NO_ENTRY}),
    Action("queue remove", "co_dj", "ws", "lounge.queue.remove", {"entryId": NO_ENTRY}),
    Action("segue approve", "co_dj", "ws", "lounge.segue.approve", {"selectedTrackId": NO_TRACK}),
    Action("segue reject", "co_dj", "ws", "lounge.segue.reject", {"selectedTrackId": NO_TRACK}),
    Action("battle open", "co_dj", "ws", "lounge.soundclash.open", {}),
    Action(
        "battle force-resolve",
        "co_dj",
        "ws",
        "lounge.soundclash.force_resolve",
        {"battleId": "none"},
    ),
    Action(
        "battle tie-break",
        "host",
        "ws",
        "lounge.soundclash.tiebreak",
        {"battleId": "none", "trackId": NO_TRACK},
    ),
    Action("mute", "host", "ws", "lounge.mod.mute", {"userId": GHOST_USER, "muted": True}),
    Action("remove person", "host", "ws", "lounge.mod.remove", {"userId": GHOST_USER}),
    Action("lock", "host", "ws", "lounge.mod.lock", {"locked": False}),
    Action("transfer host", "host", "ws", "lounge.mod.transfer_host", {"userId": GHOST_USER}),
    Action(
        "set Co-DJ", "host", "ws", "lounge.mod.set_co_dj", {"userId": GHOST_USER, "isCoDj": True}
    ),
]

REST_ACTIONS = [
    Action(
        "POST /ai/segue", "co_dj", "rest", method="POST", path="/lounges/{id}/ai/segue", json={}
    ),
    Action("POST /ai/ask", "listener", "rest", method="POST", path="/lounges/{id}/ai/ask", json={}),
    Action(
        "PATCH /settings",
        "host",
        "rest",
        method="PATCH",
        path="/lounges/{id}/settings",
        json={"soundclashEnabled": True},
        scope="fresh",
    ),
    Action("POST /start", "host", "rest", method="POST", path="/lounges/{id}/start", scope="fresh"),
    Action("POST /end", "host", "rest", method="POST", path="/lounges/{id}/end", scope="fresh"),
    Action("POST /admin/tracks", "admin", "rest", method="POST", path="/admin/tracks", json={}),
    Action(
        "PUT acoustic-profile",
        "admin",
        "rest",
        method="PUT",
        path="/admin/tracks/t_2001/acoustic-profile",
        json={},
    ),
    Action(
        "POST timeline",
        "admin",
        "rest",
        method="POST",
        path="/admin/tracks/t_2001/timeline",
        json={},
    ),
    Action(
        "POST audio",
        "admin",
        "rest",
        method="POST",
        path="/admin/tracks/t_2001/audio",
        json={},
    ),
    Action(
        "POST cover",
        "admin",
        "rest",
        method="POST",
        path="/admin/tracks/t_2001/cover",
        json={},
    ),
    Action(
        "DELETE cover",
        "admin",
        "rest",
        method="DELETE",
        path="/admin/tracks/t_2001/cover",
    ),
    Action("POST retrain", "admin", "rest", method="POST", path="/admin/recommender/retrain"),
    Action(
        "POST reset link", "admin", "rest", method="POST", path="/admin/password-resets", json={}
    ),
    Action("DELETE track", "admin", "rest", method="DELETE", path="/admin/tracks/t_2001"),
    Action(
        "another lounge's analytics",
        "admin",
        "rest",
        method="GET",
        path="/analytics/lounges/{id}",
        scope="other",
    ),
]


async def sign_in(http: httpx.AsyncClient, role: str) -> tuple[str, str]:
    email, var = ACCOUNTS[role]
    password = os.environ.get(var)
    if not password:
        raise SystemExit(f"{var} is not set; run this inside the backend container")
    r = await http.post("/auth/login", data={"username": email, "password": password})
    r.raise_for_status()
    return r.json()["user"]["id"], r.json()["accessToken"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def make_lounge(
    http: httpx.AsyncClient, owner_token: str, joiners: list[str]
) -> tuple[str, str]:
    r = await http.post(
        "/lounges",
        json={"seedTrackId": "t_2001", "vibeProfile": "RBAC check"},
        headers=bearer(owner_token),
    )
    r.raise_for_status()
    lounge_id, code = r.json()["loungeId"], r.json()["inviteCode"]
    for token in joiners:
        (
            await http.post("/lounges/join", json={"inviteCode": code}, headers=bearer(token))
        ).raise_for_status()
    return lounge_id, code


async def ws_allowed(tab: Tab, action: Action) -> tuple[bool, str]:
    reply = await tab.call(action.event, action.payload or {})
    code = reply["payload"].get("code", "ok") if reply["event"] == "lounge.error" else "ok"
    return code not in ("FORBIDDEN", "UNKNOWN_EVENT"), code


async def main() -> int:
    async with httpx.AsyncClient(base_url=API, timeout=15) as http:
        ids: dict[str, str] = {}
        tokens: dict[str, str] = {}
        for role in ROLES:
            ids[role], tokens[role] = await sign_in(http, role)
        others = [tokens[r] for r in ROLES if r != "host"]
        main_id, _ = await make_lounge(http, tokens["host"], others)
        owned_by_listener, _ = await make_lounge(http, tokens["listener"], [])
        owned_by_codj, _ = await make_lounge(http, tokens["co_dj"], [])
        fresh_id, _ = await make_lounge(
            http, tokens["host"], [t for r, t in tokens.items() if r != "host"]
        )

        tabs = {r: Tab(r, tokens[r], main_id) for r in ROLES}
        for tab in tabs.values():
            await tab.open()
            await asyncio.sleep(0.15)
        await asyncio.sleep(0.3)
        promoted = await tabs["host"].call(
            "lounge.mod.set_co_dj", {"userId": ids["co_dj"], "isCoDj": True}
        )
        if promoted["event"] != "lounge.ack":
            print("could not promote the Co-DJ:", promoted)
            return 2

        rows: list[tuple[str, str, dict[str, bool], dict[str, str]]] = []
        for action in WS_ACTIONS:
            got: dict[str, bool] = {}
            note: dict[str, str] = {}
            for role in ROLES:
                got[role], note[role] = await ws_allowed(tabs[role], action)
                if action.name == "ask the AI":
                    await asyncio.sleep(0.05)
            rows.append((action.name, action.minimum, got, note))

        for action in REST_ACTIONS:
            got = {}
            note = {}
            for role in ROLES:
                if action.scope == "other":
                    lounge = owned_by_codj if role == "listener" else owned_by_listener
                elif action.scope == "fresh":
                    lounge = fresh_id
                else:
                    lounge = main_id
                response = await http.request(
                    action.method,
                    action.path.replace("{id}", lounge),
                    headers=bearer(tokens[role]),
                    **({"json": action.json} if action.json is not None else {}),
                )
                got[role] = response.status_code not in (401, 403, 404)
                note[role] = str(response.status_code)
            rows.append((action.name, action.minimum, got, note))

        anonymous = [
            (
                a.name,
                (
                    await http.request(a.method, a.path.replace("{id}", main_id), json=a.json)
                ).status_code,
            )
            for a in REST_ACTIONS
        ]
        for tab in tabs.values():
            if tab.ws:
                await tab.ws.close()

    mismatches = 0
    print(f"{'action':30} {'needs':9} " + " ".join(f"{r:>13}" for r in ROLES))
    for name, minimum, got, note in rows:
        cells = []
        for role in ROLES:
            expected = RANK[role] >= RANK[minimum]
            ok = got[role] == expected
            mismatches += 0 if ok else 1
            cells.append(
                f"{'allow' if got[role] else 'deny':>5} {note[role][:7]:>7}{'' if ok else '!'}"
            )
        print(f"{name:30} {minimum:9} " + " ".join(f"{c:>13}" for c in cells))
    total = len(rows) * len(ROLES)
    print(f"\nrole x action cells: {total - mismatches}/{total} match the matrix in SECURITY.md")
    anon_ok = all(code == 401 for _, code in anonymous)
    print(
        f"signed-out requests to the same {len(anonymous)} REST routes: "
        f"{'all 401' if anon_ok else anonymous}"
    )
    return 0 if mismatches == 0 and anon_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
