from decimal import Decimal

from app.services.analytics import EventRow, summarise


def ev(type_, ts, **payload):
    return EventRow(type_, ts, payload)


LOG = [
    ev("join", 500, participantCount=1),
    ev("session", 1_000, action="start"),
    ev("join", 2_000, participantCount=2),
    ev("join", 3_000, participantCount=3),
    ev("leave", 4_000, participantCount=2),
    ev("sentimentTick", 10_000, score=0.5, sampleSize=0),
    ev("segue", 11_000),
    ev("battleResolved", 12_000),
    ev("aiQuestion", 13_000),
    ev("aiQuestion", 14_000),
    ev("sentimentTick", 20_000, score=0.8, sampleSize=4),
    ev("segue", 21_000),
    ev("chat", 22_000),
    ev("session", 61_999, action="end"),
]


def test_each_figure_follows_its_definition():
    s = summarise(LOG)
    assert s.duration_seconds == 60
    assert s.peak_concurrent == 3
    assert s.battles_held == 1 and s.ai_questions == 2
    assert s.tracks_played == 3
    assert s.avg_sentiment == Decimal("0.650")
    assert s.sentiment_timeline == [
        {"ts": 10_000, "score": 0.5, "sampleSize": 0},
        {"ts": 20_000, "score": 0.8, "sampleSize": 4},
    ]


def test_the_order_events_arrive_in_does_not_matter():
    assert summarise(list(reversed(LOG))) == summarise(LOG)


def test_a_lounge_still_live_ends_at_the_given_time():
    s = summarise(LOG[:-1], now_ms=31_000)
    assert s.duration_seconds == 30


def test_with_no_events_everything_is_zero_and_sentiment_is_unknown():
    s = summarise([])
    assert (s.duration_seconds, s.peak_concurrent, s.tracks_played) == (0, 0, 0)
    assert s.avg_sentiment is None and s.sentiment_timeline == []
