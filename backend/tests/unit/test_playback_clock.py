from app.gateway.playback_clock import OUTRO_SECONDS, position


def test_position_advances_with_the_monotonic_clock():
    p = position(100.0, 130.0, 214)
    assert p.seconds == 30 and p.remaining == 184 and not p.in_outro and not p.finished


def test_the_outro_begins_exactly_at_20_seconds_left():
    assert not position(0, 193.999, 214).in_outro
    assert position(0, 194, 214).in_outro
    assert OUTRO_SECONDS == 20


def test_the_track_is_finished_at_its_duration_and_position_is_clamped():
    p = position(0, 214, 214)
    assert p.finished and p.remaining == 0 and p.seconds == 214
    late = position(0, 500, 214)
    assert late.finished and late.seconds == 214 and late.remaining == 0


def test_a_clock_that_reads_earlier_than_the_start_is_treated_as_zero():
    p = position(10, 5, 100)
    assert p.seconds == 0 and p.remaining == 100 and not p.finished


def test_a_track_shorter_than_the_outro_is_in_outro_from_the_start():
    assert position(0, 0, 15).in_outro


def test_the_outro_length_is_configurable():
    assert position(0, 60, 100, outro_seconds=45).in_outro
    assert not position(0, 40, 100, outro_seconds=45).in_outro
