"""Study Desk for Windows: starts the server with no console window and keeps it running (what launchd does on a
Mac). setup.ps1 copies this file to %LOCALAPPDATA%\\Study Desk\\run.pyw; it is started at sign-in (Startup folder)
and by the Start menu shortcut (with --open: also opens Study Desk in the browser). It runs the version named in
app\\current.txt; when an update from Settings has put a new version there, the server exits with code 3 and the
new one starts at once (with the packages it needs, if they changed).
"""
import ctypes
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HOME = Path(__file__).resolve().parent
try:
    CONF = json.loads((HOME / "launch.json").read_text(encoding="utf-8"))
except (OSError, ValueError):
    CONF = {}
PORT = int(CONF.get("port") or 8890)
URL = f"http://127.0.0.1:{PORT}/"
VENV = HOME / "venv"
PY = VENV / "Scripts" / "python.exe"
DATA = HOME / "data"
NO_WINDOW = 0x08000000                         # CREATE_NO_WINDOW: the server and what it starts stay invisible


def alert(text):
    ctypes.windll.user32.MessageBoxW(None, text, "Study Desk", 0x10)


def log(text):
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "server.log", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} run.pyw: {text}\n")


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never through a school or VPN proxy


def is_desk():
    try:
        with LOCAL.open(URL + "api/setup", timeout=2) as r:
            return b'"home"' in r.read()
    except Exception:
        return False


def port_taken():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def open_when_ready():
    for _ in range(120):
        if is_desk():
            webbrowser.open(URL)
            return
        time.sleep(1)
    alert(f"Study Desk didn't start. Details are in:\n{DATA / 'server.log'}")


def one_at_a_time():
    """A lock only one run.pyw can hold: autostart and the Start menu don't start two servers."""
    import msvcrt
    DATA.mkdir(parents=True, exist_ok=True)
    f = open(DATA / "run.lock", "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except OSError:
        f.close()
        return None


def vtuple(v):
    return tuple(int(x) for x in v.split(".") if x.isdigit())


def code():
    return HOME / "app" / (HOME / "app" / "current.txt").read_text(encoding="utf-8").strip()


def env():
    e = dict(os.environ, STUDY_HOME=str(HOME), STUDY_PORT=str(PORT), STUDY_PYTHON=str(PY),
             PLAYWRIGHT_BROWSERS_PATH=str(HOME / "browsers"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
             PYTHONUNBUFFERED="1", UV_PYTHON_INSTALL_DIR=str(HOME / "python"), UV_CACHE_DIR=str(HOME / "cache" / "uv"),
             UV_PROJECT_ENVIRONMENT=str(VENV), UV_PYTHON_PREFERENCE="only-managed")
    e["PATH"] = str(HOME / "bin") + os.pathsep + e.get("PATH", "")
    if CONF.get("agy_home"):
        e["AGY_HOME"] = CONF["agy_home"]
    return e


def packages(c):
    """After an update whose uv.lock changed: install the new packages before the new version starts."""
    stamp = hashlib.sha256((c / "uv.lock").read_bytes()).hexdigest()
    mark = VENV / ".study-desk-lock"
    if mark.exists() and mark.read_text(encoding="utf-8").strip() == stamp:
        return
    with open(DATA / "install.log", "a", encoding="utf-8") as out:
        r = subprocess.run([str(HOME / "bin" / "uv.exe"), "sync", "--frozen", "--project", str(c), "--python", "3.12"],
                           env=env(), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    if r.returncode != 0:
        log("installing the new packages failed (see install.log); starting anyway")
        return
    mark.write_text(stamp, encoding="utf-8")
    browsers = HOME / "browsers" / ".study-desk-lock"         # no Chrome: Playwright's Chromium, for its new version
    chrome = [Path(os.environ.get(v, "-")) / "Google/Chrome/Application/chrome.exe"
              for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    if not any(c.exists() for c in chrome) and (not browsers.exists() or browsers.read_text(encoding="utf-8").strip() != stamp):
        with open(DATA / "install.log", "a", encoding="utf-8") as out:
            r = subprocess.run([str(PY), "-m", "playwright", "install", "chromium"], env=env(), stdout=out,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if r.returncode == 0:
            browsers.parent.mkdir(parents=True, exist_ok=True)
            browsers.write_text(stamp, encoding="utf-8")


def tidy(c):
    """Keep the version in use and the one before it; older version folders go."""
    import shutil
    old = sorted((d for d in (HOME / "app").iterdir() if d.is_dir() and d != c and vtuple(d.name)), key=lambda d: vtuple(d.name))
    for d in old[:-1]:
        shutil.rmtree(d, ignore_errors=True)


def serve():
    quick = 0
    while True:
        c = code()
        packages(c)
        tidy(c)
        start = time.time()
        with open(DATA / "server.log", "a", encoding="utf-8") as out:
            p = subprocess.Popen([str(PY), "-X", "utf8", "-u", str(c / "server.py")], cwd=str(c), env=env(), stdout=out,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            rc = p.wait()
        if rc == 3:                            # updated from Settings: start the new version now
            log(f"restarting for the new version ({code().name})")
            continue
        if rc == 4:                            # Settings → Remove Study Desk
            log("removed from Settings: not starting again")
            return
        log(f"the server stopped (code {rc})")
        quick = quick + 1 if time.time() - start < 120 else 0
        if quick >= 3:
            alert(f"Study Desk keeps stopping. Details are in:\n{DATA / 'server.log'}")
            return
        time.sleep(10)


def main():
    show = "--open" in sys.argv
    if is_desk():
        if show:
            webbrowser.open(URL)
        return
    lock = one_at_a_time()
    if not lock:                               # another run.pyw is starting it right now
        if show:
            open_when_ready()
        return
    if port_taken():
        alert(f"Another program on this computer is using port {PORT}. Close it and open Study Desk again.")
        return
    if show:
        threading.Thread(target=open_when_ready, daemon=True).start()
    serve()


if __name__ == "__main__":
    main()
