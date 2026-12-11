"""Which INTO centre the student studies at: its IntoStudy and Compass addresses, the email domains its teachers
write from, and the programme's name for the AI's instructions. Chosen in the setup guide (step 1) and kept in
data/centre.json. Until a centre is chosen (and in copies set up before there was a choice) it is INTO Manchester.

The IntoStudy addresses below were checked on 11 Dec 2026: each answers with its own "Login - INTO …" D2L page.
Compass addresses can't be checked from outside (Compass's firewall answers the same for any name), so only
Manchester's is known; at other centres the student pastes theirs from the browser's address bar.
"""
import json
import os
import re

import paths

FILE = paths.DATA / "centre.json"
STAFF_ALL = ("intoglobal.com", "iupl.onmicrosoft.com", "my-into.com")   # INTO staff at any centre
CENTRES = {
    "man": {"name": "INTO Manchester", "programme": "NCUK International Foundation Year", "exams": "NCUK IFY",
            "intostudy": "https://man.intostudy.com", "compass": "https://intomanchester-uk.compass.education",
            "staff": ["manchester.ac.uk", "ncuk.ac.uk"]},
    "londonwec": {"name": "INTO London", "intostudy": "https://londonwec.intostudy.com"},
    "city": {"name": "INTO City (City St George's, University of London)", "intostudy": "https://city.intostudy.com",
             "staff": ["city.ac.uk", "citystgeorges.ac.uk"]},
    "qub": {"name": "INTO Queen's University Belfast", "intostudy": "https://qub.intostudy.com", "staff": ["qub.ac.uk"]},
}
DEFAULT = {"programme": "International Foundation Programme", "exams": "foundation programme", "compass": "", "staff": []}
INTOSTUDY_RE = re.compile(r"https://[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")
COMPASS_RE = re.compile(r"https://[a-z0-9-]+\.compass\.education")


def site(url, pattern):
    """'https://host' from what the student pasted (a whole address is fine), or '' if it isn't one."""
    url = (url or "").strip().lower()
    if url and "://" not in url:
        url = "https://" + url
    m = re.match(r"https://[^/?#\s]+", url)
    return m.group(0) if m and pattern.fullmatch(m.group(0)) else ""


def saved():
    try:
        c = json.loads(FILE.read_text(encoding="utf-8"))
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def get():
    """{id, name, programme, exams, intostudy, compass, staff, chosen} for the student's centre."""
    s = saved()
    cid = s.get("id") if s.get("id") in CENTRES or s.get("id") == "other" else "man"
    c = {**DEFAULT, **CENTRES.get(cid, {}), "id": cid, "chosen": bool(s.get("id"))}
    if cid == "other":
        c.update(name=s.get("name") or "INTO", intostudy=s.get("intostudy", ""))
    if s.get("compass"):
        c["compass"] = s["compass"]
    c["compass"] = (os.environ.get("COMPASS_URL") or c["compass"]).rstrip("/")
    c["staff"] = [*STAFF_ALL, *c["staff"]]
    return c


def choose(cid, name="", intostudy="", compass=""):
    """Save the centre from the setup guide; returns the new get()."""
    if cid not in CENTRES and cid != "other":
        raise ValueError("Choose your INTO centre.")
    out = {"id": cid}
    if cid == "other":
        out["name"] = re.sub(r"\s+", " ", str(name)).strip()[:80] or "INTO"
        out["intostudy"] = site(intostudy, INTOSTUDY_RE)
        if not out["intostudy"]:
            raise ValueError("Paste your IntoStudy address, like https://xxx.intostudy.com (open IntoStudy and copy it "
                             "from the address bar).")
    if compass:
        out["compass"] = site(compass, COMPASS_RE)
        if not out["compass"]:
            raise ValueError("A Compass address looks like https://xxxx.compass.education. Copy it from the address "
                             "bar while you're on Compass.")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(FILE)
    return get()


def public():
    """What the setup guide shows: the centre and the list to choose from."""
    return {**get(), "list": [{"id": k, "name": v["name"], "intostudy": v["intostudy"], "compass": v.get("compass", "")}
                              for k, v in CENTRES.items()]}
