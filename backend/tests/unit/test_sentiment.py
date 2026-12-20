import pytest

from app.ai_dj.sentiment import (
    ENERGY_CAP,
    SentimentWindow,
    bucket_for,
    prepare,
    score_sentiment,
)


class TestScoring:
    @pytest.mark.parametrize(
        "text",
        ["this is a banger 🔥", "this goes off", "sick beat", "🔥🔥🔥", "no skips on this playlist",
         "sooo gooood", "this hits different", "turn it up!", "goated DJ"],
    )  # fmt: skip
    def test_party_slang_and_emoji_are_positive(self, text):
        assert score_sentiment(text).bucket == "positive"

    @pytest.mark.parametrize(
        "text",
        ["so mid", "this is boring 😴", "skip this one", "hard pass", "I am sick of this",
         "this would put me to sleep", "meh", "👎", "so repetitive and dull"],
    )  # fmt: skip
    def test_slang_for_dislike_is_negative(self, text):
        assert score_sentiment(text).bucket == "negative"

    @pytest.mark.parametrize(
        "text",
        ["what time does this end?", "is the host here?", "hello everyone",
         "who is the host of the second battle?",
         "the progress bar is at one minute", ""],
    )  # fmt: skip
    def test_questions_and_logistics_are_neutral(self, text):
        assert score_sentiment(text).bucket == "neutral"

    def test_negation_flips(self):
        assert score_sentiment("not boring at all").compound > 0
        assert score_sentiment("not good").compound < 0

    def test_compound_is_always_in_range(self):
        for text in ["love " * 80, "hate " * 80, "🔥" * 500, "a" * 5000]:
            assert -1 <= score_sentiment(text).compound <= 1

    def test_stretched_letters_are_shortened(self):
        assert "soo" in prepare("sooo") and "ooo" not in prepare("gooood")

    def test_a_phrase_beats_its_own_words(self):
        assert score_sentiment("no skips").compound > 0 > score_sentiment("skip").compound

    def test_bucket_thresholds(self):
        assert bucket_for(0.25) == "positive" and bucket_for(0.2499) == "neutral"
        assert bucket_for(-0.25) == "negative" and bucket_for(-0.2499) == "neutral"

    def test_scoring_is_deterministic(self):
        assert score_sentiment("this slaps 🔥") == score_sentiment("this slaps 🔥")


class TestRoomScore:
    def test_an_empty_room_is_neutral_with_no_trend(self):
        r = SentimentWindow().current(100.0)
        assert (r.score, r.trend, r.sample_size) == (0.5, 0.0, 0)

    def test_the_score_follows_the_mood_and_stays_in_range(self):
        w = SentimentWindow()
        w.add(0, 1.0)
        assert w.current(0).score == 1.0
        w = SentimentWindow()
        w.add(0, -1.0)
        assert w.current(0).score == 0.0

    def test_recent_messages_count_more(self):
        w = SentimentWindow()
        w.add(0, -1.0)
        w.add(40, 1.0)
        assert w.current(40).score > 0.5

    def test_messages_older_than_60_seconds_are_forgotten(self):
        w = SentimentWindow()
        w.add(0, 1.0)
        assert w.current(59.9).sample_size == 1
        r = w.current(60.1)
        assert r.sample_size == 0 and r.score == 0.5

    def test_a_reaction_counts_half_as_much_as_a_message(self):
        w = SentimentWindow()
        w.add(0, 1.0)
        w.add(0, -1.0, reaction=True)
        assert w.current(0).score == pytest.approx(0.5 + 0.5 * (0.5 / 1.5), abs=1e-3)

    def test_each_energy_vote_moves_the_score_by_five_points(self):
        w = SentimentWindow()
        w.energy_vote(0, "a", +1)
        assert w.current(1).score == pytest.approx(0.55)
        w.energy_vote(1, "b", -1)
        w.energy_vote(1, "c", -1)
        assert w.current(2).score == pytest.approx(0.45)

    def test_a_user_has_one_active_vote_and_a_new_one_replaces_it(self):
        w = SentimentWindow()
        w.energy_vote(0, "a", +1)
        w.energy_vote(1, "a", +1)
        assert w.current(2).score == pytest.approx(0.55)
        w.energy_vote(2, "a", -1)
        assert w.current(3).score == pytest.approx(0.45)
        w.energy_vote(3, "a", 0)
        assert w.current(4).score == pytest.approx(0.5)

    def test_energy_votes_are_capped_at_plus_minus_20_points(self):
        w = SentimentWindow()
        for i in range(30):
            w.energy_vote(0, f"u{i}", +1)
        assert w.current(1).score == pytest.approx(0.5 + ENERGY_CAP)
        w2 = SentimentWindow()
        for i in range(30):
            w2.energy_vote(0, f"u{i}", -1)
        assert w2.current(1).score == pytest.approx(0.5 - ENERGY_CAP)

    def test_energy_votes_expire_with_the_window(self):
        w = SentimentWindow()
        w.energy_vote(0, "a", +1)
        assert w.current(61).score == 0.5

    def test_the_score_is_clamped_even_with_votes_on_top(self):
        w = SentimentWindow()
        w.add(0, 1.0)
        for i in range(10):
            w.energy_vote(0, f"u{i}", +1)
        assert w.current(0).score == 1.0

    def test_trend_is_up_when_the_newest_bucket_is_happier_than_the_oldest(self):
        w = SentimentWindow()
        w.add(10, -0.6)
        w.add(50, 0.6)
        assert w.current(60).trend == pytest.approx(1.0)

    def test_trend_is_down_when_the_room_sours(self):
        w = SentimentWindow()
        w.add(10, 0.5)
        w.add(55, -0.25)
        assert w.current(60).trend == pytest.approx(
            -1.0 * 1.0 if False else -1.0 * min(1, 2 * 0.75)
        )

    def test_trend_is_zero_when_either_end_has_no_messages(self):
        w = SentimentWindow()
        w.add(55, 1.0)
        assert w.current(60).trend == 0.0
        w2 = SentimentWindow()
        w2.add(10, 1.0)
        assert w2.current(60).trend == 0.0


class TestBurst:
    def test_fifteen_negative_messages_pull_a_happy_room_below_0_4_within_one_window(self):
        w = SentimentWindow()
        t = 0.0
        while t < 60:
            w.add(t, score_sentiment("this is a banger, love it 🔥").compound)
            t += 5
        steady = w.current(t).score
        assert steady > 0.65
        for i in range(15):
            w.add(t + i * 2, score_sentiment("this is boring, so mid, skip 😴").compound)
        after = w.current(t + 30).score
        assert after < 0.4, (steady, after)

    def test_a_busier_room_moves_less_which_is_why_the_burst_test_fixes_the_message_rate(self):
        def after_burst(every: float) -> float:
            w = SentimentWindow()
            t = 0.0
            while t < 60:
                w.add(t, 0.8)
                t += every
            for i in range(15):
                w.add(t + i * 2, -0.7)
            return w.current(t + 30).score

        assert after_burst(2.5) > after_burst(5.0)


class TestLearnedScorer:
    def _rows(self):
        import csv

        from app.ai_dj.sentiment import DATA

        with DATA.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_it_is_trained_on_dev_and_train_rows_only(self):
        from app.ai_dj.sentiment import TRAINING_SPLITS

        assert set(TRAINING_SPLITS) == {"dev", "train"}

    def test_no_held_out_message_is_also_a_training_message(self):
        rows = self._rows()
        trained = {r["text"].strip().lower() for r in rows if r["split"] in ("dev", "train")}
        held = {r["text"].strip().lower() for r in rows if r["split"] in ("test", "test2")}
        assert trained.isdisjoint(held)

    def test_every_split_is_balanced_across_the_three_labels(self):
        rows = self._rows()
        for split in ("dev", "test", "test2"):
            counts = {
                label: sum(1 for r in rows if r["split"] == split and r["label"] == label)
                for label in ("positive", "neutral", "negative")
            }
            assert len(set(counts.values())) == 1, (split, counts)

    @pytest.mark.parametrize(("split", "floor"), [("test", 0.80), ("test2", 0.75)])
    def test_held_out_accuracy_does_not_fall_below_what_was_reported(self, split, floor):
        rows = [r for r in self._rows() if r["split"] == split]
        right = sum(1 for r in rows if score_sentiment(r["text"]).bucket == r["label"])
        assert right / len(rows) >= floor

    def test_compound_is_the_probability_gap_and_stays_in_range(self):
        scored = score_sentiment("this is a banger 🔥")
        assert 0 < scored.compound <= 1 and scored.bucket == "positive"
        assert score_sentiment("   ") == score_sentiment("")
