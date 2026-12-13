"""The memory model and planner on fixed sequences (spec section 19).   python -m unittest discover -s tests"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import repetition as R  # noqa: E402

T0 = date(2027, 1, 4)        # a Monday


def run(grades, target=0.87, on_time=True, start=T0):
    """Answer on each due day; returns the list of intervals and the final unit."""
    u, day, gaps = {"key": "t", "state": "diagnostic"}, start, []
    for g in grades:
        u = R.update(u, g, day, target)
        gap = (date.fromisoformat(u["next_due"]) - day).days
        gaps.append(gap)
        day = date.fromisoformat(u["next_due"]) if on_time else day + timedelta(days=1)
    return gaps, u


class Curve(unittest.TestCase):
    def test_ninety_percent_at_S(self):
        self.assertAlmostEqual(R.retrievability(10, 10), 0.9, places=6)

    def test_t_zero_and_tiny_stability(self):
        self.assertEqual(R.retrievability(0, 5), 1.0)
        self.assertGreater(R.retrievability(3, 0), 0)          # no division by zero

    def test_interval_from_target(self):
        self.assertEqual(R.days_for(10, 0.90), 10)
        self.assertEqual(R.days_for(0.01, 0.87), 1)            # at least one day


class Series(unittest.TestCase):
    def test_good_series_87(self):
        gaps, _ = run(["good"] * 4)
        self.assertEqual(gaps, [3, 7, 16, 37])

    def test_first_stability_at_90_equals_days(self):
        u = R.update({}, "good", T0, 0.90)
        self.assertAlmostEqual(u["stability"], 3.0, places=3)

    def test_hard_slower_than_good(self):
        self.assertLess(run(["good", "hard", "hard", "hard"])[0][-1], run(["good"] * 4)[0][-1])

    def test_easy_faster_but_finite(self):
        gaps, u = run(["easy"] * 4)
        self.assertGreater(gaps[-1], run(["good"] * 4)[0][-1])
        self.assertLess(gaps[-1], 400)

    def test_again_good_good_recovers_slowly(self):
        _, good = run(["good", "good", "good"])
        gaps, u = run(["good", "good", "again", "good", "good"])
        self.assertEqual(gaps[2], 1)                           # Again: tomorrow
        self.assertLess(u["stability"], good["stability"] * 2.3)

    def test_high_difficulty_shorter(self):
        a = R.update({"stability": 5, "difficulty": 5, "last_review": "2027-01-01", "next_due": "2027-01-08"}, "good", "2027-01-08")
        b = R.update({"stability": 5, "difficulty": 9, "last_review": "2027-01-01", "next_due": "2027-01-08"}, "good", "2027-01-08")
        self.assertLess(b["next_due"], a["next_due"])

    def test_success_never_lowers_stability(self):
        u = {"stability": 10, "difficulty": 10, "last_review": "2027-01-01", "next_due": "2027-01-15"}
        self.assertGreaterEqual(R.update(u, "hard", "2027-01-02")["stability"], 10.5)   # even very early

    def test_three_agains_relearn(self):
        _, u = run(["good", "again", "again", "again"])
        self.assertEqual(u["state"], "needs_relearning")
        _, u2 = run(["good", "again", "again", "again", "good"])
        self.assertEqual(u2["state"], "review")
        self.assertEqual(u2["again_streak"], 0)

    def test_late_success_grows_more_than_on_time(self):
        u = {"stability": 5, "difficulty": 5, "last_review": "2027-01-01", "next_due": "2027-01-08"}
        on_time = R.update(u, "good", "2027-01-08")["stability"]
        late = R.update(u, "good", "2027-01-20")["stability"]
        early = R.update(u, "good", "2027-01-03")["stability"]
        self.assertLess(early, on_time)
        self.assertGreater(late, on_time)


class Grades(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(R.suggest_grade(0.4), "again")
        self.assertEqual(R.suggest_grade(0.6), "hard")
        self.assertEqual(R.suggest_grade(0.8), "good")
        self.assertEqual(R.suggest_grade(0.95), "easy")

    def test_hints_and_shown_answer(self):
        self.assertEqual(R.suggest_grade(1.0, hints=1), "good")
        self.assertEqual(R.suggest_grade(1.0, hints=2), "hard")
        self.assertEqual(R.suggest_grade(1.0, shown_first=True), "again")
        self.assertEqual(R.suggest_grade(0.3, hints=1), "again")

    def test_low_confidence_and_single_mcq(self):
        self.assertEqual(R.suggest_grade(1.0, confidence="low"), "good")
        self.assertEqual(R.suggest_grade(1.0, single_auto=True), "good")

    def test_slow_only_with_history(self):
        self.assertEqual(R.suggest_grade(1.0, seconds=500), "easy")
        self.assertEqual(R.suggest_grade(1.0, seconds=500, typical_seconds=100), "good")


class Plan(unittest.TestCase):
    def units(self, n=6, init=True):
        out = []
        for i in range(n):
            u = {"key": f"u{i}", "tid": f"t{i}", "weight": 1 / n, "state": "review" if init else "not_started"}
            if init:
                u.update(stability=3.0, difficulty=5, last_review=T0.isoformat(), next_due=(T0 + timedelta(days=3)).isoformat())
            out.append(u)
        return out

    def test_plan_without_ai(self):
        p = R.plan_exam({"id": "e1", "date": (T0 + timedelta(days=40)).isoformat()}, self.units(), {}, {}, T0)
        self.assertEqual(p["phase"], "base")
        self.assertTrue(p["realistic"])
        self.assertIsNotNone(p["forecast"])

    def test_exam_closer_compresses(self):
        far = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=60)).isoformat()}, self.units(1), {}, {}, T0)
        near = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=12)).isoformat()}, self.units(1), {}, {}, T0)
        n_far = sum(len(x["items"]) for x in far["calendar"])
        n_near = sum(len(x["items"]) for x in near["calendar"])
        self.assertGreaterEqual(n_near, 2)                      # still at least two contacts
        self.assertGreater(n_far, n_near - 1)
        for x in near["calendar"]:
            self.assertGreaterEqual(x["date"], T0.isoformat())  # no dates in the past

    def test_deficit_is_shown(self):
        p = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=5)).isoformat()}, self.units(40, init=False), {},
                        {"minutes": 30}, T0)
        self.assertFalse(p["realistic"])
        self.assertGreater(p["short_minutes"], 0)
        self.assertGreater(p["extra_per_day"], 0)

    def test_rest_days_get_nothing(self):
        p = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=30)).isoformat()}, self.units(), {},
                        {"rest_days": [6]}, T0)
        for x in p["calendar"]:
            if date.fromisoformat(x["date"]).weekday() == 6:
                self.assertEqual(x["items"], [])

    def test_last_days_are_light(self):
        p = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=30)).isoformat()}, self.units(), {}, {}, T0)
        self.assertEqual([x for x in p["calendar"][-2:] if x["items"]], [])

    def test_unknown_not_counted_as_zero(self):
        p = R.plan_exam({"id": "e", "date": (T0 + timedelta(days=30)).isoformat()}, self.units(3, init=False), {}, {}, T0)
        self.assertIsNone(p["forecast"])
        self.assertEqual(p["no_data"], 3)


class Queue(unittest.TestCase):
    def test_minutes_and_rest_day(self):
        units = [{"key": f"u{i}", "tid": f"t{i}", "subject": "A" if i % 2 else "B", "state": "review", "stability": 3,
                  "difficulty": 5, "last_review": "2027-01-01", "next_due": "2027-01-04"} for i in range(30)]
        items, info = R.daily_queue(units, [], {}, {}, {"minutes": 20}, T0)
        self.assertLessEqual(info["minutes"], 20)
        self.assertGreater(info["moved_to_later"], 0)
        items, info = R.daily_queue(units, [], {}, {}, {"rest_days": [0]}, T0)   # T0 is a Monday
        self.assertEqual(items, [])

    def test_each_unit_once_and_interleaved(self):
        units = [{"key": f"u{i}", "tid": f"t{i}", "subject": "A" if i < 3 else "B", "state": "review", "stability": 3,
                  "difficulty": 5, "last_review": "2027-01-01", "next_due": "2027-01-04"} for i in range(6)]
        items, _ = R.daily_queue(units, [], {}, {}, {}, T0)
        keys = [x["unit"] for x in items]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(items[i]["subject"] != items[i + 1]["subject"] for i in range(len(items) - 1)))


class Weights(unittest.TestCase):
    def test_average_marks_per_paper(self):
        papers = [{"status": "ready", "questions": [{"marks": 10, "confidence": 1, "topics": [{"id": "a", "share": 1}]}]},
                  {"status": "ready", "questions": [{"marks": 10, "confidence": 1, "topics": [{"id": "b", "share": 1}]},
                                                    {"marks": 10, "confidence": 1, "topics": [{"id": "a", "share": 1}]}]},
                  {"status": "ready", "reserved": True, "questions": [{"marks": 99, "confidence": 1, "topics": [{"id": "b"}]}]}]
        w, info = R.paper_weights(papers, ["a", "b", "c"])
        self.assertEqual(info["papers"], 2)
        self.assertEqual(info["quality"], "low")
        self.assertGreater(w["a"], w["b"])                     # a: 10 per paper, b: 5 per paper
        self.assertGreater(w["c"], 0)                          # no evidence ≠ dropped
        self.assertAlmostEqual(sum(w.values()), 1.0)

    def test_no_papers_uniform(self):
        w, info = R.paper_weights([], ["a", "b"])
        self.assertEqual(info["quality"], "none")
        self.assertEqual(w, {"a": 0.5, "b": 0.5})


class Auto(unittest.TestCase):
    def test_checks(self):
        self.assertEqual(R.check_auto({"type": "mcq", "answer_index": 2}, 2), (1, 1))
        self.assertEqual(R.check_auto({"type": "numeric", "answer": "9.81"}, "about 9.8 m/s2"), (1, 1))
        self.assertEqual(R.check_auto({"type": "numeric", "answer": "9.81"}, "10"), (0, 1))
        self.assertEqual(R.check_auto({"type": "short", "answer": "mitochondria|mitochondrion"}, " Mitochondrion. "), (1, 1))
        self.assertIsNone(R.check_auto({"type": "written"}, "anything"))


class Calibration(unittest.TestCase):
    def test_needs_enough_answers(self):
        self.assertIsNone(R.calibrate([{"t": 3, "S": 3, "ok": True}] * 50))

    def test_moves_towards_truth_within_limit(self):
        import random
        rnd = random.Random(1)
        rows = []
        for _ in range(400):                                   # this student forgets slower: true S is 1.5 × model
            S, t = rnd.uniform(2, 20), rnd.uniform(1, 30)
            rows.append({"t": t, "S": S, "ok": rnd.random() < R.retrievability(t, S * 1.5), "personal": 1.0})
        f = R.calibrate(rows, 1.0)
        self.assertIsNotNone(f)
        self.assertGreater(f, 1.0)
        self.assertLessEqual(f, 1.15 + 1e-9)


if __name__ == "__main__":
    unittest.main()
