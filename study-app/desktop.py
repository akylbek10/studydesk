"""What differs between macOS and Windows: opening files, folders and terminals, the clipboard, program folders,
and file names. Everything else in Study Desk is the same on both."""
import os
import shlex
import subprocess
from pathlib import Path

WINDOWS = os.name == "nt"
NAME = "computer" if WINDOWS else "Mac"          # "on this computer" / "on this Mac" in messages


def open_path(p):
    """A file, folder or web address in its own app (Word, Explorer/Finder, the browser)."""
    if WINDOWS:
        os.startfile(str(p))
    else:
        subprocess.run(["open", str(p)], check=False, timeout=20)


def reveal(p):
    """Show a file or folder selected in Explorer / Finder."""
    if WINDOWS:
        subprocess.run(["explorer", "/select,", str(p)], timeout=20)   # explorer's exit code means nothing
    else:
        subprocess.run(["open", "-R", str(p)], timeout=20)


def copy_text(text):
    if WINDOWS:     # clip.exe reads UTF-16 with a byte-order mark correctly (any language in the path)
        subprocess.run(["clip"], input=("﻿" + text).encode("utf-16-le"), timeout=10)
    else:
        subprocess.run(["pbcopy"], input=text, text=True, timeout=10)


def command_line(argv):
    """One program and its arguments as a line to type in this system's terminal."""
    if WINDOWS:
        return "& " + " ".join("'" + str(a).replace("'", "''") + "'" for a in argv)
    return " ".join(shlex.quote(str(a)) for a in argv)


TLS12 = "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 'Tls12'; "


def fresh_env():
    """Windows: the environment of a new PowerShell window as if the student opened it: without Study Desk's own
    settings (uv, Python, Playwright) and with PATH as it is now in the registry (an installer may have changed it
    after Study Desk started)."""
    import winreg
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("UV_", "STUDY_", "PLAYWRIGHT_", "PYTHON", "VIRTUAL_ENV"))}
    parts = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError:
            pass
    env["PATH"] = os.pathsep.join([*map(str, program_dirs()), *parts]) if parts else path_with(program_dirs())
    return env


def open_terminal(command):
    """Run a command in a new terminal window the student can see and type in (sign-ins, installs).
    False if the window couldn't be opened."""
    try:
        if WINDOWS:
            subprocess.Popen(["powershell.exe", "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                             creationflags=subprocess.CREATE_NEW_CONSOLE, close_fds=True, env=fresh_env())
            return True
        r = subprocess.run(["osascript", "-e", "on run argv", "-e", 'tell application "Terminal" to do script (item 1 of argv)',
                            "-e", 'tell application "Terminal" to activate', "-e", "end run", command],
                           capture_output=True, text=True, timeout=20)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


TERMINAL_HELP = ("Couldn't open a PowerShell window." if WINDOWS else
                 "Couldn't open Terminal. Allow Study Desk to control Terminal in System Settings → "
                 "Privacy & Security → Automation, then try again.")


def program_dirs():
    """Where the AI apps' installers put their programs (the server doesn't see PATH changes made after it started)."""
    home = Path.home()
    dirs = [home / ".local/bin", home / ".kimi-code/bin", home / ".npm-global/bin", home / ".bun/bin"]
    if WINDOWS:
        for var, sub in (("APPDATA", "npm"), ("LOCALAPPDATA", "Programs"), ("ProgramFiles", "nodejs")):
            if os.environ.get(var):
                dirs.append(Path(os.environ[var]) / sub)
    else:
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    return dirs


def path_with(dirs):
    """PATH with these folders first, joined the way this system joins it (: on Mac, ; on Windows)."""
    return os.pathsep.join([*map(str, dirs), os.environ.get("PATH", "" if WINDOWS else "/usr/bin:/bin")])


def exe(name):
    """The file name of a program: agy.exe on Windows, agy on Mac."""
    return name + ".exe" if WINDOWS else name


def chrome():
    """Google Chrome's program, or None."""
    if WINDOWS:
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            p = Path(os.environ.get(var, "-")) / "Google/Chrome/Application/chrome.exe"
            if p.exists():
                return p
        return None
    for p in (Path("/Applications/Google Chrome.app"), Path.home() / "Applications/Google Chrome.app"):
        if p.exists():
            return p
    return None


def open_chrome(url):
    """Open an address in Google Chrome (chrome:// pages open only this way)."""
    if WINDOWS:
        c = chrome()
        if not c:
            raise ValueError("Google Chrome isn't installed. Install it, then try again.")
        subprocess.Popen([str(c), url], close_fds=True)
    else:
        subprocess.run(["open", "-a", "Google Chrome", url], timeout=20)


WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def fit(rel, base, room=250):
    """A course file's place ('Course/01 Module/file.pdf') that Windows accepts under base: no CON/NUL… names, and
    short enough that base + it + '.txt' (its text copy) stays under Windows' 260-character limit. Long parts are
    cut and get 4 characters of their original name's hash, so two cut names never collide and the same file always
    gets the same place. On a Mac it is returned as it is (files already downloaded keep their names)."""
    if not WINDOWS:
        return rel
    import hashlib
    parts = [p for p in rel.split("/") if p]
    for i, p in enumerate(parts):
        if p.split(".")[0].upper() in WIN_RESERVED:
            parts[i] = "_" + p
    budget = room - len(str(base)) - len(parts) - len(".txt")
    while sum(map(len, parts)) > budget:
        i = max(range(len(parts)), key=lambda k: len(parts[k]))
        p = parts[i]
        if len(p) <= 16:
            break                                  # can't get shorter: Windows refuses it, the sync reports it
        stem, dot, ext = p.rpartition(".")
        if not dot or len(ext) > 6 or i < len(parts) - 1:
            stem, ext = p, ""
        tag = "~" + hashlib.sha1(p.encode()).hexdigest()[:4]
        keep = max(8, len(stem) - (sum(map(len, parts)) - budget) - len(tag))
        parts[i] = stem[:keep].rstrip(" .") + tag + ("." + ext if ext else "")
    return "/".join(parts)
