"""Adaptive spaced repetition for topics and subtopics: the memory model, the exam plan and the daily queue.

Pure functions on plain dicts (standard library only), so they can be tested without the server. The server keeps
the data (data/repetition/) and calls these. Design: «Study Desk — спецификация интервального повторения».

Model "sd-fsrs-1", an adaptive FSRS-like model (not the official FSRS):
- forgetting curve R(t, S) = (1 + 19/81 · t/S)^(-1/2): R = 90 % when t = S;
- the interval for a target R is I = S · (R^-2 − 1) / (19/81), rounded up, at least 1 day;
- first answer: Again → S = 0.5 and 1 day; Hard/Good/Easy → 1/3/7 days, S worked back from that interval;
- success: S' = max(S + step, S · growth · q · timing · personal), q = clamp(1 − 0.04 (D − 5), 0.75, 1.25);
- "timing" (our addition): sqrt((1 − R now) / (1 − R on the planned day)), clamped 0.6–1.6. It is exactly 1 when
  the review happens on the planned day, so the series stays 3 → 7 → 16 → 37 days (87 %), but an early review grows
  less and a successful late one more, as in FSRS;
- failure: S' = max(0.5, 0.3 S), next day; three Agains in a row → needs_relearning;
- difficulty D (1–10, start 5): Again +1, Hard +0.3, Good −0.1, Easy −0.3.
"""
import math
from datetime import date, timedelta

MODEL = {
    "version": "sd-fsrs-1",
    "factor": 19 / 81,
    "target": 0.87, "target_range": (0.85, 0.90), "exam_target": 0.90,
    "first_days": {"hard": 1, "good": 3, "easy": 7}, "first_again_stability": 0.5,
    "difficulty_start": 5.0, "difficulty_step": {"again": 1.0, "hard": 0.3, "good": -0.1, "easy": -0.3},
    "growth": {"hard": 1.5, "good": 2.3, "easy": 3.0}, "min_step": {"hard": 0.5, "good": 1.0, "easy": 1.0},
    "again_keep": 0.3, "again_min": 0.5, "relearn_after": 3,
    "timing_range": (0.6, 1.6),
    "bands": [(0.90, "easy"), (0.75, "good"), (0.50, "hard"), (0.0, "again")],
    "minutes": {"card": 0.5, "mcq": 1.25, "numeric": 1.5, "short": 1.25, "written_per_mark": 1.5, "learn": 30,
                "diagnostic": 3, "unit": 4},
    "final_days": 10, "consolidation_days": 14, "light_days": 2, "min_contacts": 2,
    "calibration": {"min_answers": 200, "every_days": 7, "max_change": 0.15, "range": (0.6, 1.6), "holdout": 0.3},
}
GRADES = ("again", "hard", "good", "easy")
RANK = {g: i for i, g in enumerate(GRADES)}
DEFAULTS = {"minutes": 40, "rest_days": [], "target": 0.87, "exam_target": 0.90, "reserve": 2}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def d(x):
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


# ---------- the forgetting curve ----------
def retrievability(t, stability):
    """Chance of recalling it t days after the last graded answer."""
    if stability is None:
        return None
    return (1 + MODEL["factor"] * max(0.0, t) / max(0.01, stability)) ** -0.5


def days_for(stability, target):
    """Days until R falls to the target (at least 1, rounded up)."""
    raw = stability * (target ** -2 - 1) / MODEL["factor"]
    return max(1, math.ceil(raw - 1e-9))


def stability_for(days, target):
    """The S for which the target is reached after `days` days."""
    return days * MODEL["factor"] / (target ** -2 - 1)


def recall_on(unit, when):
    """R on a given date, or None if the unit has no memory state yet."""
    if unit.get("stability") is None or not unit.get("last_review"):
        return None
    return retrievability((d(when) - d(unit["last_review"])).days, unit["stability"])


# ---------- one answer → a grade ----------
def suggest_grade(pct, hints=0, shown_first=False, empty=False, confidence="ok", single_auto=False,
                  seconds=None, typical_seconds=None):
    """The grade proposed after checking (the student may change it). pct 0–1."""
    if shown_first or empty or pct is None:
        return "again"
    g = next(name for lo, name in MODEL["bands"] if pct >= lo)
    cap = "easy"
    if hints >= 2:
        cap = "hard"
    elif hints == 1:
        cap = "good"
    if confidence == "low" or single_auto:       # a single right answer to a multiple-choice question can be a guess
        cap = min(cap, "good", key=RANK.get)
    if g == "easy" and seconds and typical_seconds and seconds > 2 * typical_seconds:
        cap = min(cap, "good", key=RANK.get)     # an unusually slow answer (only with 5+ earlier ones to compare)
    return min(g, cap, key=RANK.get) if g != "again" else "again"


# ---------- the memory update ----------
def update(unit, grade, on, target=None, personal=1.0):
    """The unit after a graded answer on date `on` (returns a new dict)."""
    assert grade in GRADES
    target = target or MODEL["target"]
    u = dict(unit)
    on = d(on)
    first = u.get("stability") is None
    D = u.get("difficulty") or MODEL["difficulty_start"]
    if first:
        if grade == "again":
            S, days = MODEL["first_again_stability"], 1
        else:
            days = MODEL["first_days"][grade]
            S = stability_for(days, target)
    else:
        S0 = u["stability"]
        if grade == "again":
            S = max(MODEL["again_min"], MODEL["again_keep"] * S0)
        else:
            q = clamp(1.0 - 0.04 * (D - 5), 0.75, 1.25)
            t = (on - d(u["last_review"])).days if u.get("last_review") else 0
            planned = (d(u["next_due"]) - d(u["last_review"])).days if u.get("next_due") and u.get("last_review") else t
            R, R_plan = retrievability(t, S0), retrievability(max(1, planned), S0)
            timing = clamp(math.sqrt(max(1e-6, 1 - R) / max(1e-6, 1 - R_plan)), *MODEL["timing_range"])
            S = max(S0 + MODEL["min_step"][grade], S0 * MODEL["growth"][grade] * q * timing * personal)
        days = 1 if grade == "again" else days_for(S, target)
        D = clamp(D + MODEL["difficulty_step"][grade], 1.0, 10.0)
    if first:
        D = MODEL["difficulty_start"]
    u.update(stability=round(S, 4), difficulty=round(D, 3), last_review=on.isoformat(),
             next_due=(on + timedelta(days=days)).isoformat(), model=MODEL["version"], personal=personal)
    u["reps"] = u.get("reps", 0) + 1
    if grade == "again":
        u["lapses"] = u.get("lapses", 0) + 1
        u["again_streak"] = u.get("again_streak", 0) + 1
        u["last_lapse"] = on.isoformat()
        if u["again_streak"] >= MODEL["relearn_after"]:
            u["state"], u["relearn_reason"] = "needs_relearning", f"{u['again_streak']} Agains in a row"
        elif u.get("state") != "needs_relearning":
            u["state"] = "review"
    else:
        u["again_streak"] = 0
        u["state"] = "review"                     # a passed diagnostic brings a relearned unit back
        u.pop("relearn_reason", None)
    return u


# ---------- exams: weights from past papers ----------
def paper_weights(papers, scope):
    """{tid: weight} (sum 1) from analysed, non-reserved papers, and how good that evidence is.
    weight ∝ frequency × average marks when present = average marks per paper."""
    usable = [p for p in papers if p.get("status") == "ready" and not p.get("reserved")
              and p.get("paper_type", "full_paper") == "full_paper"]      # topic worksheets would weigh their own topic
    per = {t: 0.0 for t in scope}
    present = {t: 0 for t in scope}
    for p in usable:
        seen = set()
        for q in p.get("questions", []):
            if (q.get("confidence") or 0) < 0.6 or q.get("needs_review") and not q.get("manual"):
                continue
            for x in q.get("topics", []):
                if x.get("id") in per:
                    per[x["id"]] += float(q.get("marks") or 0) * float(x.get("share") or 1)
                    seen.add(x["id"])
        for t in seen:
            present[t] += 1
    n = len(usable)
    if not n or not scope:
        return {t: 1 / len(scope) for t in scope} if scope else {}, {"papers": n, "quality": "none"}
    ev = {t: (present[t] / n) * (per[t] / present[t] if present[t] else 0) for t in scope}
    top = sum(ev.values())
    if not top:
        return {t: 1 / len(scope) for t in scope}, {"papers": n, "quality": "none"}
    base = 0.25 * min([v for v in ev.values() if v] or [top / len(scope)])      # never drop a topic from the plan
    raw = {t: ev[t] or base for t in scope}
    s = sum(raw.values())
    return ({t: v / s for t, v in raw.items()},
            {"papers": n, "quality": "low" if n < 3 else "ok",
             "no_evidence": sorted(t for t in scope if not ev[t])})


# ---------- the plan for one exam ----------
def phase(days_left):
    if days_left <= MODEL["final_days"]:
        return "final"
    if days_left <= MODEL["final_days"] + MODEL["consolidation_days"]:
        return "consolidation"
    return "base"


def capped_interval(days, day, exam):
    """An interval that still leaves room for another contact before the exam (halving towards it)."""
    left = (d(exam) - d(day)).days
    return max(1, min(days, left // 2 if left > 2 else 1))


def is_rest(day, rest_days):
    return d(day).weekday() in (rest_days or [])


def plan_exam(exam, units, weights, settings, today, minutes_per_unit=None):
    """Coverage, memory forecast, evidence, a day-by-day calendar to the exam and any time deficit.
    units: the exam's units (dicts with key, tid, state, stability, last_review, next_due, weight)."""
    s = {**DEFAULTS, **(settings or {})}
    today, exam_day = d(today), d(exam["date"])
    left = (exam_day - today).days
    mpu = minutes_per_unit or MODEL["minutes"]["unit"]
    total_w = sum(u["weight"] for u in units) or 1
    active = [u for u in units if u.get("state") not in ("suspended", "orphaned")]
    init = [u for u in active if u.get("stability") is not None]
    diagnosed_w = sum(u["weight"] for u in init)
    fc = [(u["weight"], recall_on(u, exam_day)) for u in init]
    forecast = sum(w * r for w, r in fc) / sum(w for w, _ in fc) if fc else None
    plan = {"exam_id": exam["id"], "date": exam["date"], "days_left": left, "phase": phase(max(0, left)),
            "coverage": round(diagnosed_w / total_w, 3), "forecast": round(forecast, 3) if forecast is not None else None,
            "units": len(units), "initialized": len(init), "no_data": len(active) - len(init),
            "model": MODEL["version"], "built": today.isoformat()}
    # calendar: every contact each unit needs, placed day by day within the minutes
    days = [today + timedelta(days=i) for i in range(max(0, left))]
    cap = {x: (0 if is_rest(x, s["rest_days"]) else s["minutes"]) for x in days}
    load = {x: 0.0 for x in days}
    cal = {x.isoformat(): [] for x in days}
    deficit = []
    target = s["target"]

    def put(day_idx, item, minutes):
        for j in range(day_idx, len(days)):
            if load[days[j]] + minutes <= cap[days[j]] or (cap[days[j]] and not load[days[j]] and minutes > cap[days[j]]):
                load[days[j]] += minutes
                cal[days[j].isoformat()].append(item)
                return j
        deficit.append({**item, "minutes": minutes})
        return None

    learn_by = max(0, left - MODEL["final_days"] - 1)     # first learning should be done before the final phase
    order = sorted(active, key=lambda u: -u["weight"])
    for u in order:
        if u.get("stability") is None:                    # learn it first, then a diagnostic, then reviews
            if u.get("state") in ("not_started", "learning"):
                j = put(0, {"unit": u["key"], "kind": "learn"}, MODEL["minutes"]["learn"])
                if j is None:
                    continue
                if j > learn_by and left > MODEL["final_days"]:
                    deficit.append({"unit": u["key"], "kind": "late_learning", "minutes": 0})
                start = j + 1
            else:
                start = 0
            j = put(start, {"unit": u["key"], "kind": "diagnostic"}, MODEL["minutes"]["diagnostic"])
            if j is None:
                continue
            S, last = stability_for(MODEL["first_days"]["good"], target), j
        else:
            S, last = u["stability"], None
        nxt = d(u["next_due"]) if last is None else days[last] + timedelta(days=capped_interval(days_for(S, target), days[last], exam_day))
        idx = max(0, (nxt - today).days)
        contacts = 0
        while idx < len(days) and (exam_day - days[idx]).days > MODEL["light_days"]:
            j = put(idx, {"unit": u["key"], "kind": "review"}, mpu)
            if j is None:
                break
            contacts += 1
            S = S * MODEL["growth"]["good"]
            idx = j + capped_interval(days_for(S, target), days[j], exam_day)
        if contacts < MODEL["min_contacts"] and left > 3 * MODEL["min_contacts"] and u["weight"] >= 0.5 / max(1, len(active)):
            deficit.append({"unit": u["key"], "kind": "few_contacts", "contacts": contacts, "minutes": 0})
    need = sum(load.values()) + sum(x["minutes"] for x in deficit)
    have = sum(cap.values())
    short = sum(x["minutes"] for x in deficit)
    open_days = sum(1 for x in days if cap[x])
    plan.update(calendar=[{"date": k, "minutes": round(load[d(k)], 1), "rest": not cap[d(k)], "items": v}
                          for k, v in cal.items()],
                need_minutes=round(need), have_minutes=round(have), short_minutes=round(short),
                deficit=deficit[:200],
                extra_per_day=math.ceil(short / open_days) if short and open_days else 0,
                realistic=not short and not any(x["kind"] == "late_learning" for x in deficit))
    return plan


# ---------- what to do today ----------
def priority(unit, exams_of_unit, weights, today, exam_target):
    """Exam priority of an initialized unit: Σ weight × max(0, exam target − R on the exam day), plus overdue."""
    p = 0.0
    for e in exams_of_unit:
        r = recall_on(unit, e["date"])
        p += weights.get((e["id"], unit["key"]), 0) * max(0.0, exam_target - (r if r is not None else 0))
    if unit.get("next_due") and d(unit["next_due"]) < d(today):
        p += 0.01 * min(30, (d(today) - d(unit["next_due"])).days)
    if unit.get("last_lapse") and (d(today) - d(unit["last_lapse"])).days <= 7:
        p += 0.02
    return p


def daily_queue(units, cards, exams_of_unit, weights, settings, today, minutes_of=None):
    """Today's items within the minutes: overdue important units, today's reviews (weakest first), diagnostics,
    then due cards; subjects interleaved; each unit once."""
    s = {**DEFAULTS, **(settings or {})}
    today = d(today)
    budget = 0 if is_rest(today, s["rest_days"]) else s["minutes"]
    mins = minutes_of or (lambda u: MODEL["minutes"]["unit"])
    due, diag = [], []
    for u in units:
        if u.get("state") in ("suspended", "orphaned", "needs_relearning", "not_started", "learning"):
            continue
        if u.get("stability") is None:
            if u.get("state") == "diagnostic" and exams_of_unit.get(u["key"]):
                diag.append(u)
            continue
        if d(u["next_due"]) <= today:
            due.append(u)
    pr = {u["key"]: priority(u, exams_of_unit.get(u["key"], []), weights, today, s["exam_target"]) for u in due + diag}
    overdue = sorted((u for u in due if d(u["next_due"]) < today), key=lambda u: -pr[u["key"]])
    todays = sorted((u for u in due if d(u["next_due"]) == today), key=lambda u: recall_on(u, today) or 0)
    diag.sort(key=lambda u: -sum(weights.get((e["id"], u["key"]), 0) for e in exams_of_unit.get(u["key"], [])))
    picked, used, left_over = [], 0.0, 0
    for kind, group in (("overdue", overdue), ("review", todays), ("diagnostic", diag)):
        for u in group:
            m = mins(u)
            if used + m > budget:
                left_over += 1
                continue
            picked.append({"kind": kind, "unit": u["key"], "tid": u["tid"], "subject": u.get("subject", ""),
                           "minutes": m, "priority": round(pr.get(u["key"], 0), 4),
                           "recall": round(recall_on(u, today), 3) if u.get("stability") is not None else None})
            used += m
    for c in cards:
        if used + MODEL["minutes"]["card"] > budget:
            left_over += 1
            continue
        picked.append({"kind": "card", "card": c["id"], "tid": c["topic"], "subject": c.get("subject", ""),
                       "minutes": MODEL["minutes"]["card"]})
        used += MODEL["minutes"]["card"]
    return interleave(picked), {"minutes": round(used, 1), "budget": budget, "moved_to_later": left_over,
                                "rest_day": budget == 0 and bool(s["rest_days"])}


def interleave(items):
    """Alternate subjects so the same subject (and kind) doesn't run on; order within a subject is kept."""
    by = {}
    for it in items:
        by.setdefault(it.get("subject", ""), []).append(it)
    out, last = [], None
    while any(by.values()):
        keys = sorted((k for k in by if by[k]), key=lambda k: (k == last, -len(by[k])))
        k = keys[0]
        out.append(by[k].pop(0))
        last = k
    return out


# ---------- personal forgetting speed ----------
def calibrate(attempts, current=1.0):
    """A better personal factor from graded answers, or None. Fit on the earlier part, accept only if it predicts
    the later part better than the current one. attempts: [{t, S, ok}] in time order (S = stability then, t = days)."""
    c = MODEL["calibration"]
    rows = [a for a in attempts if a.get("S") and a.get("t") is not None and a.get("ok") is not None]
    if len(rows) < c["min_answers"]:
        return None
    cut = int(len(rows) * (1 - c["holdout"]))
    train, test = rows[:cut], rows[cut:]

    def loss(rs, f):
        tot = 0.0
        for a in rs:
            r = clamp(retrievability(a["t"], a["S"] * f / (a.get("personal") or 1.0)), 1e-4, 1 - 1e-4)
            tot -= math.log(r) if a["ok"] else math.log(1 - r)
        return tot / max(1, len(rs))
    lo, hi = c["range"]
    cands = [round(lo + i * 0.05, 2) for i in range(int((hi - lo) / 0.05) + 1)]
    best = min(cands, key=lambda f: loss(train, f))
    best = clamp(best, current - c["max_change"], current + c["max_change"])
    return round(best, 3) if loss(test, best) < loss(test, current) - 1e-4 else None


# ---------- answers checked without AI ----------
def norm_text(s):
    import re
    return re.sub(r"\s+", " ", re.sub(r"[^\w.%-]+", " ", str(s or "").lower())).strip(" .-")


def check_auto(q, answer):
    """(score, max) for multiple choice, numeric and short answers; None if it needs a marker."""
    t = q.get("type")
    if t == "mcq":
        try:
            return (1, 1) if int(answer) == int(q["answer_index"]) else (0, 1)
        except (TypeError, ValueError):
            return (0, 1)
    if t == "numeric":
        import re
        m = re.search(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?", str(answer or "").replace(",", ""))
        try:
            want = float(q["answer"])
        except (TypeError, ValueError, KeyError):
            return None
        if not m:
            return (0, 1)
        got = float(m.group(0))
        tol = float(q.get("tolerance") or 0) or abs(want) * 0.01 or 0.001
        return (1, 1) if abs(got - want) <= tol else (0, 1)
    if t == "short":
        accepted = [norm_text(x) for x in str(q.get("answer", "")).split("|") if x.strip()]
        return (1, 1) if norm_text(answer) in accepted else (0, 1)
    return None
