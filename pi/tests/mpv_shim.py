"""A stand-in for the `mpv` program in tests (built on libmpv, which takes the same options): the CI machine may not
have the mpv program. Usage like mpv: mpv_shim.py --opt=value ... FILE."""
import os
import sys

import mpv

opts, files, script_opts = {}, [], []
for a in sys.argv[1:]:
    if a.startswith("--"):
        k, _, v = a[2:].partition("=")
        if k == "script-opts-append":            # several, like mpv: all of them count
            script_opts.append(v)
            continue
        opts[k.replace("-", "_")] = v if _ else "yes"
    else:
        files.append(a)
for k in ("no_terminal",):
    opts.pop(k, None)
if script_opts:
    opts["script_opts"] = ",".join(script_opts)
if "scripts_append" in opts:                 # the mpv program's list option; libmpv takes the plain list
    opts["scripts"] = opts.pop("scripts_append")
if os.environ.get("STREAMINC_MPV_AO"):
    opts["ao"] = os.environ["STREAMINC_MPV_AO"]
playlist = opts.pop("playlist", None)
start = opts.pop("playlist_start", None)
idle = opts.get("idle")
opts["idle"] = "yes"                      # loading happens right after start-up, then the real setting applies
p = mpv.MPV(**opts)
if playlist:
    for line in open(playlist, encoding="utf-8"):
        if line.strip() and not line.startswith("#"):
            p.playlist_append(line.strip())
    p.playlist_pos = int(start or 0)
for f in files:
    p.loadfile(f)
p["idle"] = idle or "no"                  # only once something is loaded (else mpv would close right away)
p.wait_for_shutdown()
p.terminate()
