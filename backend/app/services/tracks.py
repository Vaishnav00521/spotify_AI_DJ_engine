import asyncio
import base64
import binascii
import hashlib
import os
import re
import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_dj.camelot import KeyRelation, relation
from app.ai_dj.matcher import bpm_check
from app.db.models import (
    DjLounge,
    Interaction,
    QueueEntry,
    SoundclashBattle,
    SoundclashCandidate,
    Track,
    TrackTimelineEvent,
)
from app.errors import AppError, conflict, not_found, validation_error
from app.schemas.tracks import (
    AcousticIn,
    AcousticOut,
    AcousticProfileOut,
    AudioOut,
    CompatibleOut,
    CompatiblePage,
    CoverOut,
    DeletedTrack,
    LikedPage,
    LikeState,
    TimelineCreate,
    TimelineItem,
    TrackCreate,
    TrackDetailOut,
    TrackOut,
    TrackPage,
    num,
    to_decimal,
)

MAX_PAGE = 100
MAX_AUDIO_BYTES = 25 * 1024 * 1024
AUDIO_TYPES = ("ogg", "wav", "mp3")
MAX_COVER_BYTES = 5 * 1024 * 1024
COVER_TYPES = ("png", "jpg", "webp")
_TRACK_ID_LOCK = 71_001
_EVENT_ID_LOCK = 71_002


def acoustic_of(t: Track) -> AcousticOut:
    return AcousticOut(
        bpm=num(t.bpm), camelot_key=t.camelot_key, energy=num(t.energy), valence=num(t.valence)
    )


def track_out(t: Track) -> TrackOut:
    return TrackOut(
        track_id=t.id,
        title=t.title,
        artist=t.artist,
        duration_seconds=t.duration_seconds,
        audio_asset_url=t.audio_asset_url,
        cover_asset_url=t.cover_asset_url,
        acoustic=acoustic_of(t),
    )


def track_detail(t: Track) -> TrackDetailOut:
    return TrackDetailOut(**track_out(t).model_dump(), artist_bio=t.artist_bio)


def _encode_cursor(track_id: str) -> str:
    return base64.urlsafe_b64encode(track_id.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError):
        raise AppError(400, "BAD_REQUEST", "That page cursor is not valid.") from None
    if not re.fullmatch(r"t_\d+", raw):
        raise AppError(400, "BAD_REQUEST", "That page cursor is not valid.")
    return raw


def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search_tracks(
    db: AsyncSession,
    *,
    q: str | None,
    bpm_min: float | None,
    bpm_max: float | None,
    keys: list[str],
    energy_min: float | None,
    energy_max: float | None,
    limit: int,
    cursor: str | None,
) -> TrackPage:
    stmt = select(Track).order_by(Track.id)
    if q:
        pattern = f"%{_like_escape(q.strip())}%"
        stmt = stmt.where(
            Track.title.ilike(pattern, escape="\\") | Track.artist.ilike(pattern, escape="\\")
        )
    if bpm_min is not None:
        stmt = stmt.where(Track.bpm >= Decimal(str(bpm_min)))
    if bpm_max is not None:
        stmt = stmt.where(Track.bpm <= Decimal(str(bpm_max)))
    if keys:
        stmt = stmt.where(Track.camelot_key.in_(keys))
    if energy_min is not None:
        stmt = stmt.where(Track.energy >= Decimal(str(energy_min)))
    if energy_max is not None:
        stmt = stmt.where(Track.energy <= Decimal(str(energy_max)))
    if cursor:
        stmt = stmt.where(Track.id > _decode_cursor(cursor))
    rows = (await db.execute(stmt.limit(limit + 1))).scalars().all()
    page = rows[:limit]
    return TrackPage(
        items=[track_out(t) for t in page],
        next_cursor=_encode_cursor(page[-1].id) if len(rows) > limit else None,
    )


async def get_track(db: AsyncSession, track_id: str) -> Track:
    track = await db.get(Track, track_id)
    if track is None:
        raise not_found("Track not found.")
    return track


async def acoustic_profile(db: AsyncSession, track_id: str) -> AcousticProfileOut:
    track = await get_track(db, track_id)
    events = (
        (
            await db.execute(
                select(TrackTimelineEvent)
                .where(TrackTimelineEvent.track_id == track_id)
                .order_by(TrackTimelineEvent.ts_seconds, TrackTimelineEvent.id)
            )
        )
        .scalars()
        .all()
    )
    return AcousticProfileOut(
        track_id=track.id,
        title=track.title,
        artist=track.artist,
        acoustic=acoustic_of(track),
        timeline=[_timeline_item(e) for e in events],
    )


def _timeline_item(e: TrackTimelineEvent) -> TimelineItem:
    return TimelineItem(id=e.id, ts=e.ts_seconds, type=e.event_type, text=e.payload["text"])  # type: ignore[arg-type]


async def _next_number(db: AsyncSession, lock: int, column: str, table: str, prefix: str) -> int:
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
    result = await db.execute(
        text(
            f"SELECT COALESCE(MAX(substr({column}, {len(prefix) + 1})::int), 0) FROM {table} "  # noqa: S608
            f"WHERE {column} ~ '^{prefix}[0-9]+$'"
        )
    )
    return int(result.scalar_one()) + 1


def _apply_acoustic(track: Track, a: AcousticIn) -> None:
    track.bpm = to_decimal(a.bpm, "0.01")
    track.camelot_key = a.camelot_key
    track.energy = to_decimal(a.energy, "0.01")
    track.valence = to_decimal(a.valence, "0.01")


def sniff_audio(head: bytes) -> str | None:
    if head[:4] == b"OggS":
        return "ogg"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:3] == b"ID3":
        return "mp3"
    if len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0:
        layer, version = (head[1] >> 1) & 0x03, (head[1] >> 3) & 0x03
        if layer != 0 and version != 1:
            return "mp3"
    return None


def sniff_image(head: bytes) -> str | None:
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:3] == b"\xff\xd8\xff":
        return "jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _write_media(
    folder: Path, track_id: str, ext: str, data: bytes, kinds: tuple[str, ...]
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / f".{track_id}.{uuid.uuid4().hex}.part"
    partial.write_bytes(data)
    os.replace(partial, folder / f"{track_id}.{ext}")
    for other in kinds:
        if other != ext:
            (folder / f"{track_id}.{other}").unlink(missing_ok=True)


async def store_audio(db: AsyncSession, media_dir: str, track_id: str, data: bytes) -> AudioOut:
    track = await get_track(db, track_id)
    if not data:
        raise validation_error({"file": "The file is empty."})
    ext = sniff_audio(data[:16])
    if ext is None:
        raise validation_error(
            {"file": "Use a WAV, OGG or MP3 file."}, "That isn't a supported audio file."
        )
    await asyncio.to_thread(
        _write_media, Path(media_dir) / "tracks", track.id, ext, data, AUDIO_TYPES
    )
    track.audio_asset_url = f"/media/tracks/{track.id}.{ext}"
    await db.commit()
    return AudioOut(audio_asset_url=track.audio_asset_url)


async def store_cover(db: AsyncSession, media_dir: str, track_id: str, data: bytes) -> CoverOut:
    track = await get_track(db, track_id)
    if not data:
        raise validation_error({"file": "The file is empty."})
    ext = sniff_image(data[:16])
    if ext is None:
        raise validation_error(
            {"file": "Use a PNG, JPEG or WebP image."}, "That isn't a supported image."
        )
    await asyncio.to_thread(
        _write_media, Path(media_dir) / "covers", track.id, ext, data, COVER_TYPES
    )
    version = hashlib.sha256(data).hexdigest()[:10]
    track.cover_asset_url = f"/media/covers/{track.id}.{ext}?v={version}"
    await db.commit()
    return CoverOut(cover_asset_url=track.cover_asset_url)


def _unlink_cover(folder: Path, track_id: str) -> None:
    for ext in COVER_TYPES:
        (folder / f"{track_id}.{ext}").unlink(missing_ok=True)


async def remove_cover(db: AsyncSession, media_dir: str, track_id: str) -> None:
    track = await get_track(db, track_id)
    track.cover_asset_url = None
    await db.commit()
    await asyncio.to_thread(_unlink_cover, Path(media_dir) / "covers", track.id)


async def create_track(db: AsyncSession, body: TrackCreate) -> Track:
    number = await _next_number(db, _TRACK_ID_LOCK, "id", "tracks", "t_")
    track = Track(
        id=f"t_{max(number, 2001)}",
        title=body.title,
        artist=body.artist,
        duration_seconds=body.duration_seconds,
        artist_bio=body.artist_bio,
    )
    _apply_acoustic(track, body.acoustic)
    db.add(track)
    await db.commit()
    return track


async def replace_acoustic(db: AsyncSession, track_id: str, body: AcousticIn) -> Track:
    track = await get_track(db, track_id)
    _apply_acoustic(track, body)
    await db.commit()
    return track


async def add_timeline_event(db: AsyncSession, track_id: str, body: TimelineCreate) -> TimelineItem:
    track = await get_track(db, track_id)
    if body.ts >= track.duration_seconds:
        raise validation_error(
            {"ts": f"ts must be within the track length (0 to {track.duration_seconds - 1} s)"}
        )
    number = await _next_number(db, _EVENT_ID_LOCK, "id", "track_timeline_events", "evt_")
    event = TrackTimelineEvent(
        id=f"evt_{max(number, 9000)}",
        track_id=track_id,
        ts_seconds=body.ts,
        event_type=body.type,
        payload={"text": body.text},
    )
    db.add(event)
    await db.commit()
    return _timeline_item(event)


async def count_tracks(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(Track))).scalar_one()


async def compatible_tracks(
    db: AsyncSession, track_id: str, tolerance_pct: int, limit: int
) -> CompatiblePage:
    current = await get_track(db, track_id)
    others = (
        (await db.execute(select(Track).where(Track.id != track_id).order_by(Track.id)))
        .scalars()
        .all()
    )
    found: list[CompatibleOut] = []
    for candidate in others:
        key = relation(current.camelot_key, candidate.camelot_key)
        if key is KeyRelation.CLASH:
            continue
        bpm = bpm_check(current.bpm, candidate.bpm, Decimal(tolerance_pct))
        if not bpm.valid:
            continue
        found.append(
            CompatibleOut(
                **track_out(candidate).model_dump(),
                bpm_delta_pct=float(round(bpm.delta_pct, 1)),
                bpm_relation=bpm.relation,
                key_relation=key.value,
            )
        )
    found.sort(key=lambda c: (c.key_relation != "identical", c.bpm_delta_pct, c.track_id))
    return CompatiblePage(items=found[:limit], tolerance_pct=tolerance_pct)


async def set_like(db: AsyncSession, user_id: uuid.UUID, track_id: str, liked: bool) -> LikeState:
    await get_track(db, track_id)
    already = (
        await db.execute(
            select(func.count())
            .select_from(Interaction)
            .where(
                Interaction.user_id == user_id,
                Interaction.track_id == track_id,
                Interaction.liked.is_(True),
            )
        )
    ).scalar_one()
    if liked and already == 0:
        db.add(Interaction(user_id=user_id, track_id=track_id, lounge_id=None, liked=True))
    elif not liked and already:
        await db.execute(
            update(Interaction)
            .where(
                Interaction.user_id == user_id,
                Interaction.track_id == track_id,
                Interaction.liked.is_(True),
            )
            .values(liked=False)
        )
    await db.commit()
    return LikeState(track_id=track_id, liked=liked)


async def liked_tracks(db: AsyncSession, user_id: uuid.UUID, limit: int = 200) -> LikedPage:
    rows = (
        await db.execute(
            select(Track)
            .join(Interaction, Interaction.track_id == Track.id)
            .where(Interaction.user_id == user_id, Interaction.liked.is_(True))
            .group_by(Track.id)
            .order_by(func.max(Interaction.created_at).desc(), Track.id)
            .limit(limit)
        )
    ).scalars()
    return LikedPage(items=[track_out(t) for t in rows])


def _unlink_audio(folder: Path, track_id: str) -> None:
    for ext in AUDIO_TYPES:
        (folder / f"{track_id}.{ext}").unlink(missing_ok=True)


async def lounges_using(db: AsyncSession, track_id: str) -> set[str]:
    found: set[str] = set()
    rows = await db.execute(
        select(DjLounge.id).where(
            (DjLounge.seed_track_id == track_id) | (DjLounge.current_track_id == track_id)
        )
    )
    found.update(rows.scalars())
    found.update(
        (
            await db.execute(select(QueueEntry.lounge_id).where(QueueEntry.track_id == track_id))
        ).scalars()
    )
    found.update(
        (
            await db.execute(
                select(SoundclashBattle.lounge_id)
                .join(SoundclashCandidate, SoundclashCandidate.battle_id == SoundclashBattle.id)
                .where(SoundclashCandidate.track_id == track_id)
            )
        ).scalars()
    )
    found.update(
        (
            await db.execute(
                select(SoundclashBattle.lounge_id).where(
                    SoundclashBattle.winning_track_id == track_id
                )
            )
        ).scalars()
    )
    return found


async def delete_track(
    db: AsyncSession, media_dir: str, track_id: str, running: set[str] | None = None
) -> DeletedTrack:
    track = await get_track(db, track_id)
    title = track.title
    used = await lounges_using(db, track_id) | (running or set())
    if used:
        raise conflict(
            "TRACK_IN_USE",
            f"{title} appears in the history of {len(used)} "
            f"{'lounge' if len(used) == 1 else 'lounges'} (as a starting track, in a queue or in "
            "a battle), so it can't be deleted.",
        )
    try:
        removed = (
            await db.execute(delete(Interaction).where(Interaction.track_id == track_id))
        ).rowcount
        await db.execute(delete(Track).where(Track.id == track_id))
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise conflict(
            "TRACK_IN_USE", f"{title} was just used in a lounge, so it can't be deleted."
        ) from error
    await asyncio.to_thread(_unlink_audio, Path(media_dir) / "tracks", track_id)
    await asyncio.to_thread(_unlink_cover, Path(media_dir) / "covers", track_id)
    return DeletedTrack(track_id=track_id, removed_interactions=removed or 0)
