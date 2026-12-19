from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ai_dj.llm import LLMClient, LLMFailure
from app.ai_dj.matcher import TrackFacts
from app.ai_dj.prompts import QA_SCHEMA, build_qa_input, qa_system
from app.observability.logging import get_logger
from app.security.sanitize import sanitize_line

log = get_logger("qa")

THRESHOLD = 0.55
FULL_EVIDENCE = 3.0
NAME_ONLY_COSINE = 0.23
TOP_K = 3
MAX_QUESTION_CHARS = 300
MAX_ANSWER_WORDS = 60
NO_DATA_TEXT = "I don't have notes on that for the tracks that have played in this room."

_STOP = frozenset(
    "a an the is are was were be been being of in on at to for from by with and or but if "
    "it its this that these those what whats which who whom whose when where why how do does "
    "did can could would should will about me my you your i we they he she there here as so "
    "than then into out up down over any some tell please".split()
)
_SYNONYMS = {
    "song": "track",
    "tune": "track",
    "record": "track",
    "piece": "track",
    "speed": "tempo",
    "bpm": "tempo",
    "fast": "tempo",
    "slow": "tempo",
    "beats": "tempo",
    "sampl": "sample",
    "borrow": "sample",
    "wrote": "written",
    "write": "written",
    "compos": "written",
    "made": "written",
    "creat": "written",
    "band": "artist",
    "group": "artist",
    "duo": "artist",
    "producer": "artist",
    "mean": "defin",
    "meaning": "defin",
    "definition": "defin",
    "explain": "defin",
    "mood": "valence",
    "happy": "valence",
    "sad": "valence",
    "loud": "energy",
    "intense": "energy",
}
_WORD = re.compile(r"[a-z0-9]+")


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _stems(text: str) -> list[tuple[str, str]]:
    out = []
    for word in _WORD.findall(text.lower()):
        if word in _STOP or (len(word) == 1 and word.isalpha()):
            continue
        stem = _stem(word)
        out.append((stem, _SYNONYMS.get(stem, _SYNONYMS.get(word, stem))))
    return out


def tokens(text: str) -> list[str]:
    return [keyword for _, keyword in _stems(text)]


@dataclass(frozen=True)
class QaNote:
    id: str
    track_id: str
    label: str
    text: str


def notes_for_track(
    facts: TrackFacts, bio: str, timeline: Sequence[tuple[str, str]]
) -> list[QaNote]:
    label = f"{facts.title} by {facts.artist}"
    notes = [QaNote(eid, facts.id, label, text) for eid, text in timeline]
    if bio.strip():
        notes.append(QaNote(f"bio_{facts.id}", facts.id, label, bio.strip()))
    notes.append(
        QaNote(
            f"facts_{facts.id}",
            facts.id,
            label,
            f"{facts.title} by {facts.artist} runs at {facts.bpm.normalize():f} BPM in the key "
            f"{facts.camelot_key} on the Camelot wheel, with energy {facts.energy} and mood "
            f"(valence) {facts.valence}.",
        )
    )
    return notes


class NoteIndex:
    _body: dict[str, frozenset[str]]
    _names: dict[str, frozenset[str]]

    def __init__(self, notes: Sequence[QaNote]) -> None:
        self.notes = {n.id: n for n in notes}
        self._ids = list(self.notes)
        self._vectorizer = TfidfVectorizer(
            tokenizer=tokens,
            token_pattern=None,
            lowercase=False,
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        docs = [f"{n.label}. {n.text}" for n in self.notes.values()]
        self._matrix = self._vectorizer.fit_transform(docs) if docs else None
        self._body = {nid: frozenset(tokens(n.text)) for nid, n in self.notes.items()}
        self._names = {
            nid: frozenset(s for s, _ in _stems(n.label)) for nid, n in self.notes.items()
        }
        self._idf = (
            dict(zip(self._vectorizer.get_feature_names_out(), self._vectorizer.idf_, strict=True))
            if docs
            else {}
        )
        self._unseen = float(self._vectorizer.idf_.max()) if docs else 0.0

    def __len__(self) -> int:
        return len(self._ids)

    def _weight(self, keyword: str) -> float:
        return float(self._idf.get(keyword, self._unseen))

    def _coverage(self, pairs: Sequence[tuple[str, str]], nid: str) -> float | None:
        names = self._names[nid]
        topic = {kw for stem, kw in pairs if stem not in names}
        if not topic:
            return None
        total = sum(self._weight(kw) for kw in topic)
        hit = sum(self._weight(kw) for kw in topic if kw in self._body[nid])
        if hit == 0:
            return 0.0
        named = sum(self._weight(kw) for stem, kw in set(pairs) if stem in names)
        return (hit / total) * min(1.0, (hit + named) / FULL_EVIDENCE)

    def scores(self, question: str, allowed: set[str] | None = None) -> list[tuple[QaNote, float]]:
        pairs = _stems(question)
        if self._matrix is None or not pairs:
            return []
        query = self._vectorizer.transform([question])
        cosine = dict(zip(self._ids, (self._matrix @ query.T).toarray().ravel(), strict=True))
        ranked = []
        for nid, note in self.notes.items():
            if allowed is not None and nid not in allowed:
                continue
            cover = self._coverage(pairs, nid)
            if cover is None:
                cover = 1.0 if cosine[nid] >= NAME_ONLY_COSINE else 0.0
            ranked.append((note, float(cover), float(cosine[nid])))
        ranked.sort(key=lambda r: (-r[1], -r[2], r[0].id))
        return [(note, cover) for note, cover, _ in ranked]


def retrieve(
    index: NoteIndex,
    question: str,
    track_ids: Sequence[str],
    *,
    threshold: float = THRESHOLD,
    k: int = TOP_K,
) -> list[tuple[QaNote, float]]:
    wanted = set(track_ids)
    allowed = {nid for nid, n in index.notes.items() if n.track_id in wanted}
    return [(n, s) for n, s in index.scores(question, allowed)[:k] if s >= threshold]


@dataclass(frozen=True)
class QaAnswer:
    text: str
    confidence: str
    source_events: tuple[str, ...]
    generator: str
    latency_ms: int
    fallback_reason: str | None = None


class _ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=900)
    sourceEvents: list[str] = Field(max_length=20)  # noqa: N815
    confidence: str


def clean_question(raw: str) -> str:
    return " ".join(sanitize_line(raw).replace("<", " ").replace(">", " ").split())[
        :MAX_QUESTION_CHARS
    ]


def no_data(started: float, clock: Callable[[], float], why: str) -> QaAnswer:
    return QaAnswer(NO_DATA_TEXT, "no_data", (), "none", round((clock() - started) * 1000), why)


async def answer_question(
    question: str,
    retrieved: Sequence[QaNote],
    llm: LLMClient | None,
    *,
    model: str,
    timeout_seconds: float,
    clock: Callable[[], float] = time.monotonic,
) -> QaAnswer:
    started = clock()
    if not retrieved:
        return no_data(started, clock, "no_relevant_notes")

    def template(why: str) -> QaAnswer:
        best = retrieved[0]
        text = f"From my notes on {best.label}: {best.text}"
        return QaAnswer(text, "partial", (best.id,), "template", _ms(started, clock), why)

    if llm is None:
        return template("no_credential")
    user = build_qa_input(question, [(n.id, n.label, n.text) for n in retrieved])
    try:
        async with asyncio.timeout(timeout_seconds + 0.25):
            raw = await llm.structured(
                model=model,
                system=qa_system(MAX_ANSWER_WORDS),
                user=user,
                schema=QA_SCHEMA,
                max_tokens=500,
                timeout_seconds=timeout_seconds,
            )
        answer = _ModelAnswer.model_validate(raw)
    except TimeoutError:
        return template("timeout")
    except LLMFailure as failure:
        log.warning("qa_fallback", reason=failure.kind)
        return template(failure.kind)
    except ValidationError:
        return template("invalid")

    supplied = {n.id for n in retrieved}
    kept = tuple(dict.fromkeys(s for s in answer.sourceEvents if s in supplied))
    if len(kept) != len(set(answer.sourceEvents)):
        log.warning("unknown_source_ids_removed", removed=len(set(answer.sourceEvents)) - len(kept))
    if not kept:
        return no_data(started, clock, "no_valid_citation")
    text = sanitize_line(answer.answer)
    if not text or len(text.split()) > MAX_ANSWER_WORDS:
        return template("too_long")
    confidence = answer.confidence if answer.confidence in ("grounded", "partial") else "partial"
    return QaAnswer(text, confidence, kept, "llm", _ms(started, clock))


def _ms(started: float, clock: Callable[[], float]) -> int:
    return round((clock() - started) * 1000)
