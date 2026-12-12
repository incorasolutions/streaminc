#!/usr/bin/env python3
"""streaminc's version (from streamincOS 1.0 on): one product version plus a counter per section.

  v.  movies / video        s.  series        t.  TV (Live TV)        m.  music
  b.  base, settings and the shared interface                        os. the streamincOS system part

Each release raises the counters of the sections it changed. VERSION.json keeps them; this tool writes the forms:
  full     1.0-v0000.s0000.t0000.m0000.b0001.os0000   apps, bridge, packages, git tag, update manifest (sorts right)
  display  1.0 · v.0000 s.0000 t.0000 m.0000 b.0001 os.0000
  numeric  1.0.1   (1.0 + the sum of the counters: for the Windows installer, which takes numbers only)

  python3 tools/version.py show            print the forms
  python3 tools/version.py bump b v        raise sections b and v, then write the version into every app and the bridge
  python3 tools/version.py bump v --server   the same, but only the bridge / TV box changed (the apps keep theirs)
  python3 tools/version.py release 2.0.1   from v2.0 on: the bridge and the TV box carry one plain number
  python3 tools/version.py apply           write the current version into every app and the bridge
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "VERSION.json")
SECTIONS = ("v", "s", "t", "m", "b", "os")


def load() -> dict:
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)


def full(d: dict) -> str:
    if d.get("release"):            # from v2.0 on: one plain number (2.0, fixes 2.0.1, 2.0.2 …, bigger updates 2.1)
        return d["release"]
    return d["product"] + "-" + ".".join(f"{k}{int(d[k]):04d}" for k in SECTIONS)


def display(d: dict) -> str:
    if d.get("release"):
        return "v" + d["release"]
    return d["product"] + " · " + " ".join(f"{k}.{int(d[k]):04d}" for k in SECTIONS)


def numeric(d: dict) -> str:
    return d["product"] + "." + str(sum(int(d[k]) for k in SECTIONS))


def _sub(path: str, pattern: str, repl: str) -> None:
    p = os.path.join(ROOT, path)
    with open(p, encoding="utf-8") as f:
        s = f.read()
    n = re.subn(pattern, repl, s, count=1)
    if n[1] != 1:
        raise SystemExit(f"{path}: version line not found ({pattern})")
    with open(p, "w", encoding="utf-8") as f:
        f.write(n[0])


def apply(d: dict) -> None:
    F, D, N = full(d), display(d), numeric(d)
    _sub("pi/streaminc_tv/__init__.py", r'VERSION = "[^"]*"', f'VERSION = "{F}"')
    _sub("bridge/app/main.py", r'\nVERSION = "[^"]*"', f'\nVERSION = "{F}"')
    _sub("bridge/app/setup_page.py", r'bridge <span class="badge">[^<]*</span>', f'bridge <span class="badge">{D}</span>')
    # The TV / phone / tablet / PC apps keep the version they were last built with ("apps"): an os.-only release
    # (the TV box's system part) doesn't rebuild them, and they must not offer an update that isn't there.
    A = d.get("apps") or d
    F, N = full(A), numeric(A)
    codes = d["androidCode"]
    for mod, key in (("app", "tv"), ("phone", "phone"), ("tablet", "tablet")):
        _sub(f"android/{mod}/build.gradle.kts", r"versionCode = \d+", f"versionCode = {codes[key]}")
        _sub(f"android/{mod}/build.gradle.kts", r'versionName = "[^"]*"', f'versionName = "{F}"')
    _sub("android/desktop/build.gradle.kts", r'val appVersion = "[^"]*"', f'val appVersion = "{N}"')
    _sub("android/desktop/src/main/kotlin/com/streaminc/desktop/App.kt", r'const val APP_VERSION = "[^"]*"', f'const val APP_VERSION = "{F}"')
    vp = os.path.join(ROOT, "android", "versions.json")
    with open(vp, encoding="utf-8") as f:
        v = json.load(f)
    for k in v:
        v[k]["versionName"] = full(d) if k == "pi" else F           # the TV box (Pi) always carries the full version
    for k in ("tv", "phone", "tablet"):
        v[k]["versionCode"] = codes[k]
    with open(vp, "w", encoding="utf-8") as f:
        json.dump(v, f, indent=2)
        f.write("\n")


def main(argv: list[str]) -> None:
    d = load()
    cmd = argv[0] if argv else "show"
    if cmd == "bump":
        server = "--server" in argv          # only the bridge / TV box changed: the apps keep their version
        argv = [a for a in argv if a != "--server"]
        for k in argv[1:]:
            if k not in SECTIONS:
                raise SystemExit(f"unknown section {k} (one of {', '.join(SECTIONS)})")
            d[k] = int(d[k]) + 1
        if not server and any(k in ("v", "s", "t", "m", "b") for k in argv[1:]):     # the apps change: a new build number, rebuilt
            d["androidCode"] = {k: int(c) + 1 for k, c in d["androidCode"].items()}
            d["apps"] = {k: d[k] for k in ("product",) + SECTIONS}
        else:                                                          # os. only: the apps stay as they are
            d.setdefault("apps", {k: (d[k] - 1 if k in argv[1:] else d[k]) for k in ("product",) + SECTIONS})
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
            f.write("\n")
        apply(d)
    elif cmd == "release":           # python3 tools/version.py release 2.0.1
        d["release"] = argv[1]
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
            f.write("\n")
        apply(d)
    elif cmd == "apply":
        apply(d)
    print(f"full     {full(d)}\ndisplay  {display(d)}\nnumeric  {numeric(d)}")


if __name__ == "__main__":
    main(sys.argv[1:])
