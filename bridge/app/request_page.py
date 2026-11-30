"""Phone page for requesting movies and series (served at /request). Single HTML file, no external assets."""

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0a1530">
<title>Streaminc requests</title>
<style>
:root{--bg:#0a1530;--bg2:#060c1c;--card:#13234b;--card2:#1b2f5f;--line:#26407a;--accent:#8db4ff;
--accent2:#5a86e6;--text:#e9eef9;--body:#c6d0e6;--muted:#8e9cc0;--ok:#8fe3b4;--bad:#ff9c9c;--warn:#f2c879}
*{box-sizing:border-box}
body{margin:0;font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--text);
background:radial-gradient(900px 500px at 10% -10%,rgba(52,85,143,.45),transparent),linear-gradient(var(--bg),var(--bg2));
min-height:100vh}
main{max-width:640px;margin:0 auto;padding:20px 16px calc(40px + env(safe-area-inset-bottom))}
h1{font-weight:300;font-size:26px;margin:0}h1 b{color:var(--accent);font-weight:700}
.lead{color:var(--muted);margin:4px 0 18px;font-size:14px}
input,select{width:100%;background:var(--bg2);border:1px solid var(--line);color:var(--text);
border-radius:12px;padding:12px 14px;font:inherit}
input:focus,select:focus{outline:2px solid var(--accent);border-color:transparent}
.search{position:sticky;top:0;z-index:2;padding:10px 16px;margin:0 -16px;background:var(--bg);box-shadow:0 8px 16px -8px rgba(0,0,0,.6)}
.tabs{display:flex;gap:8px;margin:10px 0 4px}
.tabs button{flex:1}
button{background:var(--card2);color:var(--text);border:1px solid var(--line);border-radius:12px;
padding:10px 14px;font:inherit;cursor:pointer}
button.on{background:var(--accent2);border-color:var(--accent2)}
button.primary{background:var(--accent2);border-color:var(--accent2);color:#fff;font-weight:600}
button:disabled{opacity:.55}
.item{display:flex;gap:12px;padding:12px;margin:10px 0;background:rgba(19,35,75,.75);border:1px solid var(--line);
border-radius:14px}
.item img,.ph{width:70px;height:105px;border-radius:8px;object-fit:cover;background:var(--card2);flex:none}
.info{flex:1;min-width:0}
.t{font-weight:600}.sub{color:var(--muted);font-size:13px}
.ov{color:var(--body);font-size:13px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin:4px 0}
.acts{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:6px}
.acts select{width:auto;padding:8px 10px;font-size:14px}
.pill{font-size:12px;padding:3px 10px;border-radius:99px;background:var(--card2);color:var(--muted)}
.pill.ok{background:rgba(143,227,180,.14);color:var(--ok)}.pill.dl{background:rgba(141,180,255,.14);color:var(--accent)}
.bar{height:4px;border-radius:4px;background:var(--line);margin-top:6px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent)}
h2{font-size:16px;margin:24px 0 4px}
.msg{font-size:14px;margin:8px 0}.ok{color:var(--ok)}.bad{color:var(--bad)}
.who{display:flex;gap:8px;align-items:center;margin-top:8px}.who label{color:var(--muted);font-size:13px;white-space:nowrap}
#auth{background:rgba(242,200,121,.08);border:1px solid rgba(242,200,121,.35);border-radius:12px;padding:12px}
</style>
</head>
<body>
<main>
  <h1>stream<b>inc</b> requests</h1>
  <p class="lead">Find a movie or series and tap <b>Request</b>. It downloads on the server and shows up on the TV.</p>

  <div id="auth" hidden>
    <div class="msg">This bridge has an API key. Enter it once (it is remembered on this phone).</div>
    <div class="who"><input id="authkey" type="password" placeholder="Bridge API key"><button onclick="useKey()">OK</button></div>
  </div>

  <div class="who" style="margin-bottom:6px"><label for="by">Your name</label><input id="by" placeholder="optional, shown on the TV" maxlength="40"></div>
  <div class="search">
    <input id="q" type="search" placeholder="Movie or series name…" autocomplete="off" enterkeyhint="search">
    <div class="tabs"><button id="tm" class="on" onclick="setKind('movies')">Movies</button>
      <button id="ts" onclick="setKind('series')">Series</button>
      <button id="tu" onclick="setKind('music')" hidden>Music</button></div>
  </div>
  <div id="results"></div>

  <h2>Requests</h2>
  <div id="requests"><div class="msg sub">Loading…</div></div>
  <p class="sub" style="margin-top:28px">Streaminc bridge v{{VERSION}} · nothing is ever deleted from here.</p>
</main>
<script>
const $ = s => document.querySelector(s);
const store = {get(k){try{return localStorage.getItem(k)||""}catch(e){return ""}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
let key = store.get("bridgeKey"), kind = "movies", last = null, roots = {movieRoots:[], seriesRoots:[]}, requested = new Set();
$("#by").value = store.get("requestName");
$("#by").addEventListener("change", e => store.set("requestName", e.target.value.trim()));

async function api(method, path, body){
  const r = await fetch(path, {method, headers:{"Content-Type":"application/json","X-Api-Key":key},
    body: body ? JSON.stringify(body) : undefined});
  if (r.status === 401){ $("#auth").hidden = false; throw new Error("Bridge key required"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || ("HTTP " + r.status));
  return data;
}
function useKey(){ key = $("#authkey").value.trim(); store.set("bridgeKey", key); $("#auth").hidden = true; init(); }
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const idOf = it => it.type === "movie" ? "movie:" + it.tmdbId : "series:" + it.tvdbId;

let musicOn = false, lastMusic = null;
function setKind(k){ kind = k; $("#tm").classList.toggle("on", k === "movies"); $("#ts").classList.toggle("on", k === "series");
  $("#tu").classList.toggle("on", k === "music"); if (k === "music") search(); else render(); }

let timer;
$("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 450); });
$("#q").addEventListener("keydown", e => { if (e.key === "Enter"){ clearTimeout(timer); search(); e.target.blur(); } });

async function search(){
  const q = $("#q").value.trim();
  if (kind === "music") return searchMusic(q);
  if (q.length < 2){ last = null; render(); return; }
  $("#results").innerHTML = '<div class="msg sub">Searching…</div>';
  try { last = await api("GET", "/api/search?q=" + encodeURIComponent(q)); render(); }
  catch(e){ $("#results").innerHTML = `<div class="msg bad">${esc(e.message)}</div>`; }
}

function rootSelect(list){
  if (!list || list.length < 2) return "";
  return `<select class="root"><option value="">Automatic folder</option>${list.map(r =>
    `<option value="${esc(r.path)}">${esc(r.label)}</option>`).join("")}</select>`;
}

function render(){
  if (!last){ $("#results").innerHTML = ""; return; }
  const list = (kind === "movies" ? last.movies : last.series) || [];
  if (!list.length){ $("#results").innerHTML = '<div class="msg sub">Nothing found.</div>'; return; }
  $("#results").innerHTML = list.slice(0, 25).map((it, i) => {
    const img = it.poster ? `<img loading="lazy" src="${esc(it.poster)}" alt="">` : '<div class="ph"></div>';
    let action;
    if (requested.has(idOf(it))) action = '<span class="pill dl">Requested ✓</span>';
    else if (it.type === "movie" && it.hasFile) action = '<span class="pill ok">On the server</span>';
    else {
      const seasons = it.type === "series" ? `<select class="seasons"><option value="first">First season</option>
        <option value="latest">Latest season</option><option value="all">All seasons</option></select>` : "";
      const note = it.type === "series" && it.inLibrary ? '<span class="pill">In Sonarr</span>' :
                   it.inLibrary ? '<span class="pill">In Radarr, not downloaded</span>' : "";
      action = `${seasons}${rootSelect(it.type === "movie" ? roots.movieRoots : roots.seriesRoots)}
        <button class="primary" onclick="request(${i}, this)">Request</button>${note}`;
    }
    return `<div class="item">${img}<div class="info"><div class="t">${esc(it.title)}</div>
      <div class="sub">${it.type === "movie" ? "Movie" : "Series"}${it.year ? " · " + it.year : ""}</div>
      <div class="ov">${esc(it.overview)}</div><div class="acts">${action}</div></div></div>`;
  }).join("");
}

async function request(i, btn){
  const it = ((kind === "movies" ? last.movies : last.series) || [])[i];
  const box = btn.closest(".item");
  const body = {type: it.type, tmdbId: it.tmdbId, tvdbId: it.tvdbId, by: $("#by").value.trim(),
    seasons: box.querySelector(".seasons")?.value || "first", root: box.querySelector(".root")?.value || ""};
  btn.disabled = true; btn.textContent = "Requesting…";
  try {
    await api("POST", "/api/requests", body);
    requested.add(idOf(it)); render(); loadRequests();
  } catch(e){ btn.disabled = false; btn.textContent = "Request"; alert("Couldn't request: " + e.message); }
}

// ---- music (aurral): albums → "Get album", artists → "Follow"
async function searchMusic(q){
  if (q.length < 2){ $("#results").innerHTML = '<div class="msg sub">Type an artist or album.</div>'; return; }
  $("#results").innerHTML = '<div class="msg sub">Searching…</div>';
  try { lastMusic = await api("GET", "/api/music/catalog?q=" + encodeURIComponent(q)); renderMusic(); }
  catch(e){ $("#results").innerHTML = `<div class="msg bad">${esc(e.message)}</div>`; }
}
function renderMusic(){
  const r = lastMusic || {artists: [], albums: []};
  const img = u => u ? `<img loading="lazy" src="${esc(u)}" alt="">` : '<div class="ph"></div>';
  const artists = r.artists.slice(0, 6).map((a, i) => `<div class="item">${img(a.image)}<div class="info">
      <div class="t">${esc(a.name)}</div><div class="sub">Artist</div><div class="ov">${esc(a.overview)}</div>
      <div class="acts">${a.following ? '<span class="pill ok">Following</span>'
        : `<button class="primary" onclick="musicReq('artist', ${i}, this)">Follow (new releases)</button>`}</div></div></div>`);
  const albums = r.albums.slice(0, 25).map((a, i) => `<div class="item">${img(a.cover)}<div class="info">
      <div class="t">${esc(a.title)}</div><div class="sub">${esc(a.artist)}${a.year ? " · " + a.year : ""}${a.type ? " · " + esc(a.type) : ""}</div>
      <div class="acts">${a.complete ? '<span class="pill ok">In your library</span>'
        : requested.has("music:" + a.foreignAlbumId) ? '<span class="pill dl">Requested ✓</span>'
        : `<button class="primary" onclick="musicReq('album', ${i}, this)">Get album</button>`}</div></div></div>`);
  $("#results").innerHTML = (artists.concat(albums).join("")) || '<div class="msg sub">Nothing found.</div>';
}
async function musicReq(k, i, btn){
  const it = k === "artist" ? lastMusic.artists[i] : lastMusic.albums[i];
  const body = k === "artist" ? {kind: "artist", id: it.foreignArtistId, title: it.name, cover: it.image}
                              : {kind: "album", id: it.foreignAlbumId, title: it.title, artist: it.artist, cover: it.cover,
                                 artistId: it.foreignArtistId || ""};
  body.by = $("#by").value.trim();
  btn.disabled = true; btn.textContent = "Requesting…";
  try {
    await api("POST", "/api/music/request", body);
    if (k === "artist") it.following = true; else requested.add("music:" + it.foreignAlbumId);
    renderMusic(); loadRequests();
  } catch(e){ btn.disabled = false; btn.textContent = k === "artist" ? "Follow (new releases)" : "Get album"; alert("Couldn't request: " + e.message); }
}

function ago(t){ const s = Date.now()/1000 - t; if (s < 3600) return Math.max(1, Math.round(s/60)) + " min ago";
  if (s < 86400) return Math.round(s/3600) + " h ago"; return Math.round(s/86400) + " days ago"; }

async function loadRequests(){
  try {
    const {requests: videos} = await api("GET", "/api/requests");
    let songs = [];
    if (musicOn) { try { songs = (await api("GET", "/api/music/requests")).requests
      .map(r => ({...r, type: r.kind === "artist" ? "artist" : "music", poster: r.cover})); } catch(e) {} }
    const requests = videos.concat(songs).sort((a, b) => b.at - a.at);
    requests.forEach(r => requested.add(r.type === "music" ? "music:" + r.id : idOf(r)));
    $("#requests").innerHTML = requests.length ? requests.map(r => {
      const img = r.poster ? `<img loading="lazy" src="${esc(r.poster)}" alt="">` : '<div class="ph"></div>';
      const cls = r.state === "ready" ? "ok" : r.state === "downloading" ? "dl" : "";
      const seasons = r.type === "series" && r.seasons?.length ? " · Season " + r.seasons.join(", ") : "";
      return `<div class="item">${img}<div class="info"><div class="t">${esc(r.title)}</div>
        <div class="sub">${r.type === "movie" ? "Movie" : r.type === "music" ? "Album · " + esc(r.artist || "") : r.type === "artist" ? "Artist" : "Series"}${seasons}${r.by ? " · by " + esc(r.by) : ""} · ${ago(r.at)}</div>
        <div class="acts"><span class="pill ${cls}">${esc(r.status)}</span></div>
        ${r.state === "downloading" ? `<div class="bar"><i style="width:${Math.round(r.progress*100)}%"></i></div>` : ""}</div></div>`;
    }).join("") : '<div class="msg sub">No requests yet.</div>';
  } catch(e){ $("#requests").innerHTML = `<div class="msg bad">${esc(e.message)}</div>`; }
}

async function init(){
  try { roots = await api("GET", "/api/roots"); } catch(e) {}
  try { musicOn = !!(await api("GET", "/api/health")).features?.musicRequests; $("#tu").hidden = !musicOn; } catch(e) {}
  loadRequests();
}
init();
setInterval(loadRequests, 15000);
</script>
</body>
</html>
"""
