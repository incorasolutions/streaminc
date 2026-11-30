"""The page an invite link opens (/join/CODE): join on the phone, or read how to join on the TV."""
from __future__ import annotations

import html


def page(code: str, version: str) -> str:
    c = html.escape(code)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Join Streaminc</title>
<style>
:root{--bg:#0b1020;--card:#141b33;--text:#e8ecf8;--muted:#93a0c4;--accent:#8fb8ff;--bad:#ff8f8f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,sans-serif;padding:24px 16px}
main{max-width:520px;margin:0 auto}h1{font-size:28px;margin:8px 0 4px}h1 b{color:var(--accent)}
.card{background:var(--card);border-radius:16px;padding:18px;margin-top:18px}
.code{font:700 34px/1.2 ui-monospace,monospace;letter-spacing:4px;color:var(--accent);margin:6px 0}
input{width:100%;padding:12px;border-radius:10px;border:1px solid #2a3560;background:#0f1530;color:var(--text);font-size:16px}
button{margin-top:12px;width:100%;padding:13px;border:0;border-radius:10px;background:var(--accent);color:#0b1020;font-weight:700;font-size:16px}
.muted{color:var(--muted);font-size:14px}.bad{color:var(--bad)}ol{padding-left:20px;margin:6px 0}
</style></head><body><main>
<h1>stream<b>inc</b></h1>
<div id="who" class="muted">Checking your invite…</div>

<div class="card" id="tv">
  <b>On the TV</b>
  <ol class="muted"><li>Open Streaminc and choose <b>I have an invite code</b>.</li>
  <li>Type the bridge address shown below and this code:</li></ol>
  <div class="code">""" + c + """</div>
  <div class="muted">Bridge address: <b id="addr"></b></div>
</div>

<div class="card" id="phone">
  <b>On this phone</b> <span class="muted">(ask for movies and series from here)</span>
  <input id="name" placeholder="Your name (optional)" autocomplete="name">
  <button onclick="join()">Join on this phone</button>
  <div id="msg" class="muted"></div>
</div>
<p class="muted" style="margin-top:18px">Each code works the number of times the owner chose. Streaminc """ + html.escape(version) + """</p>
</main>
<script>
const code = """ + repr(code) + """;
document.getElementById("addr").textContent = location.origin;
fetch("/api/join/" + encodeURIComponent(code)).then(r => r.ok ? r.json() : Promise.reject(r))
  .then(i => { document.getElementById("who").textContent = "You're invited" + (i.name ? ", " + i.name : "") +
      (i.kind === "kids" ? " (Kids account)" : "") + "."; if (i.name) document.getElementById("name").value = i.name; })
  .catch(() => { document.getElementById("who").innerHTML = '<span class="bad">This invite isn\\'t valid any more (used up, cancelled or expired). Ask for a new one.</span>';
      document.getElementById("phone").hidden = true; document.getElementById("tv").hidden = true; });
async function join(){
  const m = document.getElementById("msg"); m.textContent = "Joining…";
  const r = await fetch("/api/join", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({code, name: document.getElementById("name").value, device: "Phone"})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok){ m.innerHTML = '<span class="bad">' + (d.detail || "Couldn't join") + '</span>'; return; }
  try { localStorage.setItem("bridgeKey", d.key);
        if (document.getElementById("name").value) localStorage.setItem("requestName", document.getElementById("name").value); } catch(e) {}
  location.href = "/request";
}
</script></body></html>"""
