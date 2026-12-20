import math

import pytest

from app.recommender import synthetic
from app.recommender.evaluate import MIN_POSITIVES, ceiling, evaluate
from app.recommender.features import Item, camelot_parts, content_vector, implicit_rating
from app.recommender.model import COLD_START_BELOW, Listen, Model
from app.recommender.taste import TasteRow, taste_profile
from scripts.recommender_eval import load_catalogue, synthetic_listens


def item(id_, bpm=124, key="8A", energy=0.7, valence=0.5):
    return Item(id_, f"Title {id_}", "Artist", bpm, key, energy, valence, 120)


def listen(user, track, *, completed=True, liked=False, played=120, co=()):
    return Listen(user, track, played, 120, completed, liked, tuple(co))


class TestFeatures:
    def test_the_content_vector_has_the_six_documented_parts(self):
        v = content_vector(item("a", bpm=130, key="3B", energy=0.8, valence=0.4))
        assert len(v) == 6
        assert v[0] == pytest.approx((130 - 60) / 140)
        assert (v[1], v[2]) == (0.8, 0.4)
        assert v[3] == pytest.approx(math.sin(2 * math.pi * 3 / 12))
        assert v[4] == pytest.approx(math.cos(2 * math.pi * 3 / 12))
        assert v[5] == 1.0

    def test_the_key_wraps_round_the_wheel(self):
        near = abs(content_vector(item("a", key="12A")) - content_vector(item("b", key="1A")))
        far = abs(content_vector(item("a", key="12A")) - content_vector(item("b", key="6A")))
        assert near[3:5].sum() < far[3:5].sum()

    @pytest.mark.parametrize("bad", ["", "13A", "0B", "8C", "A8"])
    def test_a_malformed_key_is_refused(self, bad):
        with pytest.raises(ValueError):
            camelot_parts(bad)

    @pytest.mark.parametrize(
        ("played", "completed", "liked", "expected"),
        [
            (0, False, False, 0.0),
            (60, False, False, 0.25),
            (120, True, False, 1.5),
            (120, True, True, 3.5),
            (500, False, False, 0.5),
            (30, False, True, 2.125),
        ],
    )
    def test_the_implicit_rating_formula(self, played, completed, liked, expected):
        assert implicit_rating(played, 120, completed, liked) == pytest.approx(expected)


class TestSyntheticData:
    items, labels = load_catalogue()
    durations = {i.id: i.duration_seconds for i in items}

    def plays(self, **kw):
        return synthetic.generate(self.labels, self.durations, **kw)

    def test_the_same_seed_gives_the_same_data_and_another_seed_does_not(self):
        assert self.plays(seed=3) == self.plays(seed=3)
        assert self.plays(seed=3) != self.plays(seed=4)

    def test_forty_users_in_five_groups_of_eight(self):
        users = {p.user for p in self.plays()}
        assert users == set(range(40))
        assert [sum(1 for u in users if synthetic.group_of(u) == g) for g in range(5)] == [8] * 5

    def test_every_user_has_at_least_a_fifth_of_plays_off_taste(self):
        pools = synthetic.group_pools(self.labels)
        by_user: dict[int, list[bool]] = {}
        for p in self.plays():
            by_user.setdefault(p.user, []).append(p.track_id in pools[synthetic.group_of(p.user)])
        for user, on in by_user.items():
            assert on.count(False) / len(on) >= 0.2, user

    def test_groups_come_from_the_authored_labels_not_from_the_audio_numbers(self):
        pools = synthetic.group_pools(self.labels)
        for genre, pool in zip(synthetic.GENRES, pools, strict=True):
            own = {t for t, g in self.labels.items() if g == genre}
            assert own <= pool and len(pool - own) == synthetic.HERO_PER_GROUP

    def test_a_user_never_plays_a_track_twice_and_skips_exist(self):
        plays = self.plays()
        pairs = [(p.user, p.track_id) for p in plays]
        assert len(pairs) == len(set(pairs))
        assert any(not p.completed for p in plays) and any(p.liked for p in plays)

    def test_co_listeners_really_played_the_same_track(self):
        plays = self.plays()
        played = {(p.user, p.track_id) for p in plays}
        for p in plays:
            assert all((c, p.track_id) in played and c != p.user for c in p.co_listened_with)


class TestModel:
    ITEMS = [
        item(f"t{i}", bpm=100 + 6 * i, key=f"{i % 12 + 1}A", energy=0.3 + 0.05 * i)
        for i in range(12)
    ]

    def model(self, listens, **kw):
        return Model(self.ITEMS, listens, **kw)

    def test_a_listener_with_no_history_gets_popular_tracks(self):
        crowd = [listen(f"u{i}", "t3", liked=True) for i in range(5)] + [listen("u9", "t4")]
        recs = self.model(crowd).recommend([], 3)
        assert [r.track_id for r in recs][:2] == ["t3", "t4"]
        assert {r.reason for r in recs} == {"popular"}

    def test_below_three_interactions_the_model_uses_content_only(self):
        history = [listen("me", "t1"), listen("me", "t2")]
        assert COLD_START_BELOW == 3
        _, _, used = self.model([]).scores(history)
        assert used == "content"
        _, _, used = self.model([]).scores(history + [listen("me", "t3")])
        assert used == "hybrid"

    def test_completed_and_liked_tracks_are_never_recommended(self):
        history = [
            listen("me", "t1"),
            listen("me", "t2", completed=False, liked=True),
            listen("me", "t3", completed=False, played=10),
        ]
        got = {r.track_id for r in self.model([]).recommend(history, 20)}
        assert "t1" not in got and "t2" not in got and "t3" in got

    def test_people_who_liked_what_you_like_pull_their_other_likes_up(self):
        crowd = []
        for u in ("a", "b", "c"):
            crowd += [listen(u, "t0", liked=True), listen(u, "t11", liked=True)]
        for u in ("x", "y", "z"):
            crowd += [listen(u, "t1", liked=True), listen(u, "t6", liked=True)]
        history = [listen("me", "t0", liked=True), listen("me", "t5"), listen("me", "t7")]
        top = self.model(crowd, alpha=1.0).recommend(history, 1)[0]
        assert top.track_id == "t11"

    def test_listening_with_someone_boosts_what_they_liked(self):
        crowd = [listen("pal", "t9", liked=True), listen("stranger", "t4", liked=True)]
        base = [listen("me", f"t{i}") for i in (0, 1, 2)]
        with_pal = [Listen("me", "t0", 120, 120, True, False, ("pal",))] + base[1:]
        got = self.model(crowd, alpha=1.0).recommend(with_pal, 12)
        order = [r.track_id for r in got]
        assert order.index("t9") < order.index("t4")
        assert next(r for r in got if r.track_id == "t9").reason == "co_listeners"

    def test_similar_to_names_a_track_the_user_knows(self):
        history = [listen("me", "t1"), listen("me", "t2"), listen("me", "t3")]
        recs = self.model([]).recommend(history, 5, "content")
        assert all(
            r.reason == "similar_to" and r.anchor_track_id in {"t1", "t2", "t3"} for r in recs
        )

    def test_it_is_deterministic_and_respects_k(self):
        crowd = [listen(f"u{i}", f"t{i % 12}", liked=i % 2 == 0) for i in range(30)]
        history = [listen("me", "t0"), listen("me", "t1"), listen("me", "t2")]
        first = self.model(crowd).recommend(history, 4)
        assert len(first) == 4 and first == self.model(crowd).recommend(history, 4)

    def test_an_unknown_track_in_the_history_is_ignored(self):
        history = [listen("me", "gone"), listen("me", "t1"), listen("me", "t2"), listen("me", "t3")]
        assert self.model([]).recommend(history, 3)

    def test_an_empty_catalogue_recommends_nothing(self):
        assert Model([], []).recommend([], 5) == []


class TestTasteProfile:
    def rows(self):
        return [
            TasteRow(120, "8A", 0.8, 0.6, 3.0),
            TasteRow(124, "8A", 0.7, 0.5, 1.0),
            TasteRow(130, "9A", 0.9, 0.7, 1.0),
            TasteRow(90, "3B", 0.2, 0.3, 0.1),
        ]

    def test_none_until_there_is_an_interaction(self):
        assert taste_profile([]) is None

    def test_the_profile_is_weighted_by_rating(self):
        profile = taste_profile(self.rows())
        assert profile["sampleSize"] == 4
        assert profile["bpmRange"] == {
            "min": 120,
            "median": 120,
            "max": 130,
        }
        assert profile["topKeys"][0] == {"camelotKey": "8A", "share": 0.78}
        assert profile["avgEnergy"] == pytest.approx(
            (0.8 * 3 + 0.7 + 0.9 + 0.2 * 0.1) / 5.1, abs=0.005
        )

    def test_all_zero_weights_fall_back_to_equal_weights(self):
        rows = [TasteRow(100, "1A", 0.5, 0.5, 0.0), TasteRow(140, "1A", 0.7, 0.5, 0.0)]
        assert taste_profile(rows)["avgEnergy"] == 0.6

    def test_a_single_interaction_gives_a_degenerate_but_valid_range(self):
        profile = taste_profile([TasteRow(124, "8A", 0.7, 0.6, 1.0)])
        assert profile["bpmRange"] == {"min": 124, "median": 124, "max": 124}


@pytest.fixture(scope="module")
def report():
    items, labels = load_catalogue()
    return evaluate(items, synthetic_listens(items, labels))


class TestOfflineEvaluation:
    def test_only_users_with_enough_positives_are_evaluated(self, report):
        assert 0 < report.eligible_users <= report.total_users == 40
        assert MIN_POSITIVES == 10

    def test_hybrid_beats_popularity_and_random_by_a_clear_margin(self, report):
        p = report.precision
        assert p["hybrid"] > p["popularity"] + 0.25
        assert p["hybrid"] > 3 * p["random"]
        assert p["hybrid"] >= p["content-only"]

    def test_random_is_close_to_chance_so_the_task_is_not_trivial(self, report):
        assert 0.05 < report.precision["random"] < 0.2

    def test_alpha_comes_from_the_grid_and_the_report_is_repeatable(self, report):
        items, labels = load_catalogue()
        again = evaluate(items, synthetic_listens(items, labels))
        assert report.alpha in report.validation and again.precision == report.precision


class TestCeiling:
    def _listen(self, user, track, done=True):
        return Listen(user, track, 100, 100, done, False)

    def test_a_perfect_taste_oracle_scores_one_when_only_the_held_out_tracks_remain(self):
        train = [self._listen("u1", t) for t in ("a", "b")]
        taste = {"u1": {"a", "b", "c", "d", "e", "f", "g"}}
        held = {"u1": {"c", "d", "e", "f", "g"}}
        assert ceiling(train, held, taste) == 1.0

    def test_unplayed_tracks_in_the_taste_group_pull_the_bound_below_one(self):
        train = [self._listen("u1", "a")]
        taste = {"u1": {"a"} | {f"t{i}" for i in range(20)}}
        held = {"u1": {"t0", "t1", "t2", "t3", "t4"}}
        bounds = [ceiling(train, held, taste, seed=s) for s in range(30)]
        assert 0.0 < sum(bounds) / len(bounds) < 0.6

    def test_an_abandoned_track_is_still_a_candidate(self):
        train = [self._listen("u1", "a", done=False)]
        taste = {"u1": {"a", "b", "c", "d", "e"}}
        held = {"u1": {"a", "b", "c", "d", "e"}}
        assert ceiling(train, held, taste) == 1.0
