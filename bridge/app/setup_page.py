"""The bridge's setup web page (served at /). Single HTML file, no external assets."""
from fastapi.responses import HTMLResponse

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Streaminc setup</title>
<style>
:root{--bg:#0a1530;--bg2:#060c1c;--card:#13234b;--card2:#1b2f5f;--line:#26407a;--accent:#8db4ff;
--accent2:#5a86e6;--text:#e9eef9;--body:#c6d0e6;--muted:#8e9cc0;--ok:#8fe3b4;--bad:#ff9c9c;--warn:#f2c879}
*{box-sizing:border-box}
body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--text);
background:radial-gradient(1200px 600px at 10% -10%,rgba(52,85,143,.45),transparent),linear-gradient(var(--bg),var(--bg2));
min-height:100vh}
main{max-width:1120px;margin:0 auto;padding:32px 16px 40px}
h1{font-weight:300;font-size:30px;margin:0}h1 b{color:var(--accent);font-weight:700}
.lead{color:var(--muted);margin:6px 0 26px}
section{background:rgba(19,35,75,.75);border:1px solid var(--line);border-radius:16px;padding:20px 22px;margin-bottom:18px}
section h2{font-size:17px;margin:0 0 4px;display:flex;align-items:center;gap:10px}
section p.hint{color:var(--muted);margin:0 0 14px;font-size:13.5px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px}
.grid .full{grid-column:1/-1}
label{display:block;font-size:12.5px;color:var(--muted);margin-bottom:4px}
input,select,textarea{width:100%;background:var(--bg2);border:1px solid var(--line);color:var(--text);
border-radius:10px;padding:10px 12px;font:inherit}
input:focus,select:focus,textarea:focus{outline:2px solid var(--accent);border-color:transparent}
textarea{min-height:70px;font-family:ui-monospace,Menlo,monospace;font-size:13px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:14px}
button{background:var(--card2);color:var(--text);border:1px solid var(--line);border-radius:10px;
padding:9px 16px;font:inherit;cursor:pointer}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent2);border-color:var(--accent2);color:#fff;font-weight:600;padding:12px 26px}
button.primary:hover{background:var(--accent);color:#060c1c}
.msg{font-size:13.5px}.ok{color:var(--ok)}.bad{color:var(--bad)}.warn{color:var(--warn)}
.badge{font-size:11px;padding:2px 9px;border-radius:99px;background:var(--card2);color:var(--muted)}
.badge.ok{background:rgba(143,227,180,.12);color:var(--ok)}.badge.bad{background:rgba(255,156,156,.12);color:var(--bad)}
.check{display:inline-flex;align-items:center;gap:8px;color:var(--text);font-size:14px;margin:0 18px 0 0}
.check input{width:auto}
#users a{color:var(--accent);word-break:break-all}
#users select{width:auto;min-width:140px;margin:6px 14px 6px 0;padding:6px 10px}
#users h3,#control h3,section h3{margin:18px 0 6px}
button[disabled]{opacity:.35;cursor:default}
#home-rows td{padding-top:4px;padding-bottom:4px}
.secret{position:relative}.secret button{position:absolute;right:6px;top:5px;padding:4px 10px;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:10px}
td{padding:6px 8px;border-top:1px solid var(--line);vertical-align:top;word-break:break-all}
td button,td select{white-space:nowrap;word-break:normal}
.sticky{position:sticky;bottom:0;margin-top:28px;background:linear-gradient(transparent,var(--bg2) 35%);padding:26px 0 18px}
.fix{background:rgba(242,200,121,.08);border:1px solid rgba(242,200,121,.35);border-radius:12px;padding:10px 16px;margin-top:12px;color:var(--text)}
.fix ul{margin:6px 0 0;padding-left:20px}.fix li{margin:4px 0}
code{background:var(--bg2);padding:1px 6px;border-radius:6px}
@media(max-width:640px){.grid{grid-template-columns:1fr}}
.feats{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px}.feat{border:1px solid #26407A;border-radius:8px;padding:8px 10px}.feat legend{font-weight:600;padding:0 4px}.feat label{display:block;font-size:13px;margin:3px 0}
</style>
</head>
<body>
<main>
  <h1>stream<b>inc</b> bridge <span class="badge">v2.0</span></h1>
  <p class="lead">Connect the TV app to Radarr, Sonarr and qBittorrent. Settings are saved in
    <code id="cfgfile">/config/settings.json</code> and survive updates.</p>
  <p class="lead" style="margin-top:-14px">📱 Family requests from a phone: open
    <a id="reqlink" href="/request" style="color:var(--accent)">/request</a> on any phone in your home network.</p>
<script>document.addEventListener("DOMContentLoaded",()=>{const a=document.getElementById("reqlink");a.textContent=location.origin+"/request";});</script>

  <section id="auth" hidden>
    <h2>Bridge key required</h2>
    <p class="hint">A bridge API key is set. Enter it to change settings.</p>
    <div class="row"><input id="authkey" type="password" placeholder="Bridge API key" style="max-width:320px">
      <button onclick="useKey()">Unlock</button></div>
  </section>

  <form id="form" onsubmit="return false">
  <section>
    <h2>Radarr <span class="badge" id="b-radarr">not tested</span></h2>
    <p class="hint">Movies. API key: Radarr → Settings → General → Security.</p>
    <div class="grid">
      <div><label>URL</label><input name="radarr_url" placeholder="http://192.168.1.10:7878"></div>
      <div class="secret"><label>API key</label><input name="radarr_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Default folder for new movies (family titles go to a kids folder automatically)</label><select name="radarr_root"><option value="">First one</option></select></div>
      <div><label>Quality profile for new movies</label><select name="radarr_profile"><option value="">First one</option></select></div>
    </div>
    <div class="row"><button type="button" onclick="test('radarr')">Test</button><span class="msg" id="m-radarr"></span></div>
  </section>

  <section>
    <h2>Sonarr <span class="badge" id="b-sonarr">not tested</span></h2>
    <p class="hint">Series. API key: Sonarr → Settings → General → Security.</p>
    <div class="grid">
      <div><label>URL</label><input name="sonarr_url" placeholder="http://192.168.1.10:8989"></div>
      <div class="secret"><label>API key</label><input name="sonarr_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Default folder for new series (family titles go to a kids folder automatically)</label><select name="sonarr_root"><option value="">First one</option></select></div>
      <div><label>Quality profile for new series</label><select name="sonarr_profile"><option value="">First one</option></select></div>
    </div>
    <div class="row"><button type="button" onclick="test('sonarr')">Test</button><span class="msg" id="m-sonarr"></span></div>
  </section>

  <section>
    <h2>qBittorrent <span class="badge" id="b-qbittorrent">not tested</span></h2>
    <p class="hint">Needed to play while downloading. qBittorrent 5.2+: Tools → Options → WebUI → API Key → Generate.
      Older versions: use username + password instead.</p>
    <div class="grid">
      <div><label>URL</label><input name="qbit_url" placeholder="http://192.168.1.10:8080"></div>
      <div class="secret"><label>API key (5.2+)</label><input name="qbit_api_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Username (only without API key)</label><input name="qbit_user"></div>
      <div class="secret"><label>Password (only without API key)</label><input name="qbit_pass" type="password"><button type="button" onclick="peek(this)">show</button></div>
    </div>
    <div class="row"><button type="button" onclick="test('qbittorrent')">Test</button><span class="msg" id="m-qbittorrent"></span></div>
  </section>

  <section>
    <h2>Home screen (TMDB) <span class="badge" id="b-tmdb">optional</span></h2>
    <p class="hint">Trending, Top 10, in cinemas, popular on Netflix/Disney+/Max…, "Because you watched".
      Free key: themoviedb.org → Settings → API (either the API key or the Read Access Token).</p>
    <div class="grid">
      <div class="secret full"><label>TMDB API key / Read Access Token</label><input name="tmdb_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Country (cinemas, streaming services)</label>
        <select name="tmdb_region" id="region"></select></div>
      <div><label>Language for titles and descriptions</label>
        <select name="tmdb_language" id="lang"></select></div>
    </div>
    <div class="row"><button type="button" onclick="test('tmdb')">Test</button><span class="msg" id="m-tmdb"></span></div>
  </section>

  <section>
    <h2>More ratings (MDBList) <span class="badge" id="b-mdblist">optional</span></h2>
    <p class="hint">Rotten Tomatoes (critics 🍅 and audience 🍿), Metacritic and Letterboxd scores on movie and series pages.
      Free key: mdblist.com → log in → Preferences → API access. Results are cached for a day, so the free daily
      limit is plenty.</p>
    <div class="grid">
      <div class="secret full"><label>MDBList API key</label><input name="mdblist_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
    </div>
    <div class="row"><button type="button" onclick="test('mdblist')">Test</button><span class="msg" id="m-mdblist"></span></div>
  </section>

  <section>
    <h2>Subtitle translation <span class="badge" id="b-translate">optional</span></h2>
    <p class="hint">When a title has no Romanian subtitles, the TV box can show the English ones translated, marked
      "translated". Use your own LibreTranslate server (offline, nothing leaves home) or an online LibreTranslate
      with a key. Leave empty to switch it off.</p>
    <div class="grid">
      <div class="full"><label>LibreTranslate address (e.g. http://192.168.1.10:5000)</label><input name="translate_url"></div>
      <div class="secret full"><label>API key (only for an online server)</label><input name="translate_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
    </div>
  </section>

  <section>
    <h2>Watch &amp; burn (Prowlarr2) <span class="badge" id="b-prowlarr2">optional</span></h2>
    <p class="hint">Watch a movie or one episode straight from a release without keeping it: <b>Watch &amp; burn</b>
      on every device searches your burning indexers in Prowlarr2, the bridge adds it to the burn download client
      (Transmission, Deluge, or this bridge's qBittorrent), and the bridge plays it while it downloads — not added to the library,
      seeding off, deleted after you've watched it (or 48 hours after you last played it). The category is the one
      Prowlarr2's download client puts it in.</p>
    <div class="grid">
      <div><label>Prowlarr2 address</label><input name="prowlarr2_url" placeholder="http://192.168.1.10:9697"></div>
      <div class="secret"><label>Prowlarr2 API key</label><input name="prowlarr2_key" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Download client for burns</label><select name="burn_client"><option value="transmission">Transmission</option><option value="deluge">Deluge</option><option value="qbittorrent">qBittorrent (the bridge's)</option></select></div>
      <div><label>Transmission address</label><input name="transmission_url" placeholder="http://192.168.1.10:9091"></div>
      <div><label>Transmission user (if set)</label><input name="transmission_user"></div>
      <div class="secret"><label>Transmission password (if set)</label><input name="transmission_pass" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Deluge Web UI address</label><input name="deluge_url" placeholder="http://192.168.1.10:8112"></div>
      <div class="secret"><label>Deluge Web UI password</label><input name="deluge_pass" type="password"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Label / category (optional)</label><input name="burn_category" placeholder="streaminc-burn"></div>
    </div>
    <p class="hint">Transmission / Deluge: the same download folder as the bridge can see (Folders below). A label (Transmission
      labels, Deluge's Label plugin) is optional; if set, only downloads with that label are ever burned.</p>
    <div class="row"><button type="button" onclick="test('prowlarr2')">Test Prowlarr2</button><span class="msg" id="m-prowlarr2"></span>
      <button type="button" onclick="test('transmission')">Test Transmission</button><span class="msg" id="m-transmission"></span>
      <button type="button" onclick="test('deluge')">Test Deluge</button><span class="msg" id="m-deluge"></span></div>
  </section>

  <section>
    <h2>Subtitles <span class="badge" id="b-subtitles">sources</span></h2>
    <p class="hint">Online subtitles are collected from all sources below at once. Pick your language in the TV app
      under Settings.</p>
    <label>Romanian sites (built in, no account needed)</label>
    <div class="row" style="margin-top:4px">
      <label class="check"><input type="checkbox" class="ro" value="regielive"> RegieLive</label>
      <label class="check"><input type="checkbox" class="ro" value="titrari"> Titrari.ro</label>
      <label class="check"><input type="checkbox" class="ro" value="subtitrarinoi"> Subtitrari-noi.ro</label>
    </div>
    <input type="hidden" name="romanian_sources">
    <div class="grid" style="margin-top:14px">
      <div class="secret full"><label>Subs.ro API key (optional, free from your subs.ro account → API)</label>
        <input name="subsro_api_key" type="password" placeholder="leave empty to skip Subs.ro">
        <button type="button" onclick="peek(this)">show</button></div>
    </div>
    <label style="margin-top:14px">Stremio subtitle add-ons, one manifest URL per line (OpenSubtitles v3 by default)</label>
    <textarea name="subtitle_addons" placeholder="https://opensubtitles-v3.strem.io/manifest.json"></textarea>
    <div class="row"><button type="button" onclick="test('subtitles')">Test sources</button>
      <span class="msg" id="m-subtitles">Searches Romanian subtitles for "The Matrix" on every source, from this server.</span></div>
    <div id="subs-result"></div>
  </section>

  <section>
    <h2>Music <span class="badge" id="b-music">optional</span></h2>
    <p class="hint"><b>Optional add-on</b>: listen to your music library on the TV. Works with any Subsonic-compatible
      server: <b>aurral</b>, Navidrome, Gonic, Airsonic… (aurral: its address, e.g. port 3001, and your aurral login).
      Leave empty if you don't use it. The password stays on this bridge.</p>
    <div class="grid">
      <div class="full"><label>Music server address</label><input name="music_url" placeholder="http://192.168.1.20:3001"></div>
      <div><label>Username</label><input name="music_user" autocomplete="off"></div>
      <div class="secret"><label>Password</label><input name="music_pass" type="password" autocomplete="off"><button type="button" onclick="peek(this)">show</button></div>
      <div class="secret full"><label>aurral API key (optional: aurral → Settings → Profile → API access, your
        personal key). With it, Get album / Follow artist work on the TV and the phone page (aurral downloads them).</label>
        <input name="music_api_key" type="password" autocomplete="off"><button type="button" onclick="peek(this)">show</button></div>
    </div>
    <div class="row"><button type="button" onclick="test('music')">Test</button><span class="msg" id="m-music"></span>
      <button type="button" onclick="test('aurral')">Test aurral key</button><span class="msg" id="m-aurral"></span></div>
  </section>

  <section>
    <h2>Live TV (Tvheadend) <span class="badge" id="b-tvheadend">optional</span></h2>
    <p class="hint"><b>Optional add-on</b>: leave the address empty if you don't use Tvheadend; nothing else depends on it.
      Watch your Tvheadend channels on the TV like a real television: channel up/down and number keys on
      the remote (also over HDMI-CEC), now &amp; next, programme guide. The bridge logs in and relays the streams,
      so the password stays here.</p>
    <div class="grid">
      <div class="full"><label>Tvheadend address (with port, usually 9981)</label><input name="tvh_url" placeholder="http://192.168.1.20:9981"></div>
      <div><label>Username</label><input name="tvh_user" autocomplete="off"></div>
      <div class="secret"><label>Password</label><input name="tvh_pass" type="password" autocomplete="off"><button type="button" onclick="peek(this)">show</button></div>
      <div><label>Stream profile ("pass" = original stream)</label><input name="tvh_profile" placeholder="pass"></div>
      <div><label>For channels the TV can't decode (SD/MPEG-2): transcoding profile, empty = automatic, "off"</label>
        <input name="tvh_fallback" placeholder="automatic"></div>
    </div>
    <div class="row"><button type="button" onclick="test('tvheadend')">Test</button><span class="msg" id="m-tvheadend"></span></div>
  </section>

  <section>
    <h2>Users &amp; invites <span class="badge" id="b-users">optional</span></h2>
    <p class="hint"><b>Optional add-on</b>: let family and friends use Streaminc with their own access.
      <b>Add a user for each person</b>: they get <b>one invite code</b> for <b>all their devices</b> (TV, phone,
      tablet, PC, streaminc box), and every device that uses it is the same user, with the same profiles,
      Continue watching and Watched. On a TV they choose <b>I have an invite code</b>; on a phone the link opens the
      request page. <b>New code</b> stops the old code (devices already in keep working). The same person twice? Use
      <b>Merge into…</b>: devices, profiles and history move over. <b>Kids</b> users only see the kids libraries and
      family titles. Nobody is ever deleted: <b>Revoke</b> stops all their devices, <b>Restore</b> brings them back.
      Set a <b>bridge API key</b> above first, so only invited people get in.</p>
    <div class="grid">
      <div><label>Name</label><input id="inv-name" placeholder="e.g. Ana"></div>
      <div><label>Account</label><select id="inv-kind"><option value="standard">Standard</option><option value="kids">Kids</option></select></div>
      <div><label>Access ends after (days, empty = never)</label><input id="inv-access" type="number" min="1" placeholder="never"></div>
      <div><label>Allowed</label>
        <label class="check"><input type="checkbox" id="inv-req" checked> Download &amp; request</label>
        <label class="check"><input type="checkbox" id="inv-live" checked> Live TV</label>
        <label class="check"><input type="checkbox" id="inv-music" checked> Music</label></div>
    </div>
    <div class="row"><button type="button" onclick="invite()">Add user</button><span class="msg" id="m-users"></span></div>
    <div id="users"></div>
  </section>

  <section>
    <h2>Secure connection <span class="badge" id="b-secure">checking</span></h2>
    <p class="hint">Streaminc apps connect over an encrypted connection on port <b id="sec-port">8788</b>. The bridge
      has its own certificate authority (made here, known only to your apps). Each TV, phone or PC gets its own
      certificate when it pairs (with the bridge key or an invite); without one, the connection is refused before
      anything else. <b>Revoke</b> stops a device at once, <b>Restore</b> lets it back in; nothing is deleted.
      Certificate fingerprint (the app shows the same): <code id="sec-fp">…</code></p>
    <div id="devices"></div>
    <h3>Sign a certificate request (CSR)</h3>
    <p class="hint">Certificates are made here, by the bridge's own certificate authority (nothing goes to the
      internet). Make a key and a request where it will be used, for example
      <code>openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout my.key -out my.csr -subj "/CN=my-laptop"</code>,
      paste the request below and sign it. <b>Client</b>: passes the secure port (the bridge key or a user's key is
      still needed behind it). <b>Server</b>: for one of your own services (add its names). It shows up in the list
      above: <b>Revoke</b> / <b>Restore</b> as any device. The private key never leaves your machine.
      <a href="#" onclick="downloadCa(); return false">Download the CA certificate</a> (streaminc-ca.pem) to trust them.</p>
    <textarea id="csr-pem" rows="6" style="width:100%;font-family:monospace" placeholder="-----BEGIN CERTIFICATE REQUEST-----"></textarea>
    <div class="row">
      <div><label>Kind</label><select id="csr-kind"><option value="client">Client</option><option value="server">Server</option></select></div>
      <div><label>Name (empty: the request's CN)</label><input id="csr-name"></div>
      <div><label>Valid for (days, up to 3650)</label><input id="csr-days" type="number" min="1" max="3650" value="3650"></div>
      <div><label>Extra names / IPs (server, comma separated)</label><input id="csr-hosts"></div>
    </div>
    <p><button type="button" onclick="signCsr()">Sign</button> <span id="m-csr"></span></p>
  </section>

  <section>
    <h2>App updates <span class="badge" id="b-apps">checking</span></h2>
    <p class="hint">Your TVs, phones, tablets, PCs and streaminc boxes get their app updates from this bridge. Besides
      the apps that came with the bridge, it looks for newer ones on the project's <b>GitHub Releases</b> every
      6 hours and offers them, even when the bridge itself wasn't updated. Empty = off. From where, and holding
      back updates for some devices: <a href="#control">Control</a>.</p>
    <div class="grid">
      <div><label>GitHub repository (owner/name)</label><input name="app_updates_repo" placeholder="incorasolutions/streaminc"></div>
      <div><label>&nbsp;</label><button type="button" onclick="appsCheck()">Check now</button></div>
    </div>
    <div id="apps"></div>
  </section>

  <section>
    <h2>Library metadata <span class="badge" id="b-meta">checking</span></h2>
    <p class="hint">Like Emby: the details, cast, ratings and pictures (posters, backgrounds, cast photos, episode
      stills) of every movie and series are kept in this bridge's <b>metadata</b> folder, next to settings.json. The
      library is scanned a minute after the bridge starts and every night at about 03:30; TV boxes then get everything
      from the bridge instead of the internet, and it still works when TMDB is slow or away.</p>
    <div class="grid">
      <div id="meta-status" class="hint">…</div>
      <div><button type="button" onclick="metaScan()">Scan now</button></div>
    </div>
  </section>

  <section>
    <h2>Remote access <span class="badge" id="b-remote">optional</span></h2>
    <p class="hint"><b>Optional</b>: use Streaminc outside your home, only through the secure connection above
      (paired devices only). Three steps:<br>
      <b>1.</b> A public name for your home: <b>your own DDNS name</b> (any provider or your own domain), or a free
      <b>DuckDNS</b> name. If your router already keeps the name up to date, just enter the name. Otherwise paste
      your provider's <b>update link</b> (or the DuckDNS name and token) and the bridge updates it every 5 minutes.<br>
      <b>2.</b> On your router, forward <b>one</b> port (TCP, e.g. 8788) to this server's port <b>8788</b>.
      <b>Never forward 8787</b> (the plain port stays inside your home).<br>
      <b>3.</b> Pair each TV/phone/PC once at home. After that it connects from anywhere by itself.<br>
      Watching from outside uses your home's <i>upload</i> speed: big 4K files may stutter.</p>
    <div class="grid">
      <div><label>Public name of your home (your own DDNS or DuckDNS)</label><input name="remote_host" placeholder="home.example.com"></div>
      <div><label>Port forwarded on your router</label><input name="remote_port" placeholder="8788"></div>
      <div><label>DuckDNS name (optional)</label><input name="duckdns_domain" placeholder="myhome"></div>
      <div class="secret"><label>DuckDNS token (optional)</label><input name="duckdns_token" type="password" autocomplete="off"><button type="button" onclick="peek(this)">show</button></div>
      <div class="secret full"><label>Your DDNS provider's update link (optional; empty if your router updates it). {ip} = your
        public address, e.g. https://user:password@dynupdate.no-ip.com/nic/update?hostname=home.example.com&amp;myip={ip}</label>
        <input name="ddns_update_url" type="password" autocomplete="off" placeholder="https://…/nic/update?hostname=…&amp;myip={ip}"><button type="button" onclick="peek(this)">show</button></div>
    </div>
    <div class="row"><button type="button" onclick="remoteCheck()">Check remote access</button><span class="msg" id="m-remote">Save first, then check.</span></div>
    <div id="remote"></div>
  </section>

  <section>
    <h2>Download quality</h2>
    <p class="hint">Which releases Streaminc downloads, from every source: the release lists in the apps show only these,
      and <b>Play / Download &amp; play</b> and the next episode fetched ahead pick the best release within the limit
      (the bridge searches and chooses, instead of Radarr/Sonarr's own profile). 720p–1080p plays smoothly and
      quickly from home and from outside.</p>
    <div class="grid"><div><label>Download quality</label>
      <select name="quality_range">
        <option value="720-1080">720p to 1080p (recommended)</option>
        <option value="max1080">Up to 1080p (also lower)</option>
        <option value="1080">1080p only</option>
        <option value="720">720p only</option>
        <option value="any">Any quality (also 4K)</option>
      </select></div>
      <div><label>Preferred audio (dubbed) language</label>
      <select name="audio_language">
        <option value="">No preference (original audio)</option>
        <option value="ru">Russian (dubbed / voice-over)</option>
        <option value="ro">Romanian</option>
        <option value="uk">Ukrainian</option>
        <option value="en">English</option>
        <option value="de">German</option>
        <option value="fr">French</option>
        <option value="es">Spanish</option>
        <option value="it">Italian</option>
        <option value="pt">Portuguese</option>
        <option value="pl">Polish</option>
        <option value="hu">Hungarian</option>
        <option value="tr">Turkish</option>
        <option value="cs">Czech</option>
        <option value="bg">Bulgarian</option>
      </select></div></div>
    <p class="hint">With a preferred audio language, Play / Download &amp; play and the next episode fetched ahead choose a
      release that has that audio (e.g. Russian dub, MVO voice-over) when one exists, within the quality limit; otherwise
      the best other one. In Choose release, those releases come first and are marked. The players start in that language.
      There's no separate database of dubbed audio tracks: the dub has to be in the release.</p>
  </section>

  <section>
    <h2>Skip intro <span class="badge" id="b-detect">automatic</span></h2>
    <p class="hint">Finds intros and credits by comparing the sound of a season's episodes (and black credit screens),
      in the background, for the whole library: what you start watching first, new downloads within hours, everything
      else twice a day; movies get their credits too. Needs only ffmpeg (Chromaprint when ffmpeg has it, else a
      built-in fingerprint) and only reads your files &mdash; the bridge must see your media folders at the paths in
      the path mappings below. Chapters in the file and markers you set on the TV always win.</p>
    <div class="grid"><div><label>Automatic intro &amp; credits detection</label>
      <select name="auto_detect"><option value="on">On</option><option value="off">Off</option></select></div></div>
  </section>

  <section>
    <h2>Folders <span class="badge" id="b-paths">not checked</span></h2>
    <p class="hint">The bridge reads video straight from your folders. Two steps:<br>
      <b>1.</b> In <code>docker-compose.yml</code>, mount your folders at the <b>same paths your Radarr/Sonarr/qBittorrent
      containers use</b> (e.g. <code>- /mnt/movies:/movies:ro</code>). Then leave the box below <b>empty</b>.<br>
      <b>2.</b> Only if the paths can't be the same: map them here, one per line:
      <code>path as Radarr/Sonarr/qBittorrent show it = path inside the bridge</code>.
      Press <b>Check folders</b> and it tells you exactly what's wrong.</p>
    <textarea name="path_mappings" placeholder="/downloads = /downloads&#10;/movies = /movies&#10;/tv = /tv"></textarea>
    <div class="row"><button type="button" onclick="pathcheck()">Check folders</button>
      <span class="msg" id="m-paths">Save first, then check that the bridge can see real files.</span></div>
    <div id="paths"></div>
  </section>

  <section>
    <h2>Seeding safety <span class="badge" id="b-safety">not checked</span></h2>
    <p class="hint">Settings in Radarr, Sonarr and qBittorrent that decide whether downloads stay on disk and keep seeding.
      Streaminc never deletes anything, but these apps can.</p>
    <div class="row"><button type="button" onclick="safety()">Check seeding settings</button><span class="msg" id="m-safety"></span></div>
    <div id="safety"></div>
  </section>

  <section id="control">
    <h2>Control <span class="badge" id="b-control">yours</span></h2>
    <p class="hint">What the bridge and the TV boxes do by themselves. Everything they did is in the <b>activity
      log</b> below. Changes apply after <b>Save settings</b>, without a restart; TV boxes pick them up when they
      connect and every 30 minutes.</p>
    <h3>Home rows</h3>
    <p class="hint">The Discover rows on Home, in every app (TV, phone, tablet, PC, TV box), for everyone: their order
      (↑ ↓) and whether they show. Your own rows (Continue watching, Recently added, your library) always come first.
      Rows without a TMDB key or Radarr don't show either way. Shows at once after Save settings.</p>
    <input type="hidden" name="home_rows">
    <div id="home-rows"></div>
    <div class="row"><button type="button" onclick="homeRowsReset()">Back to the default order</button></div>
    <h3>Ports</h3>
    <div class="grid">
      <div><label>Secure port your devices use at home</label><input name="secure_port" type="number" min="1" max="65535"></div>
      <div><label>Secure port the bridge listens on (inside its container)</label><input name="secure_listen" type="number" min="1" max="65535"></div>
    </div>
    <p class="hint" id="ports-hint">With Docker, keep <b>the bridge listens on</b> at 8788 and change only the left side of
      the mapping in <code>docker-compose.yml</code>, e.g. <code>"9443:8788"</code>, then set <b>your devices use</b> to
      9443. The bridge moves to a new listening port at once. Devices learn a new port the next time they connect:
      at home they reach the bridge on the plain port meanwhile, so nobody needs to pair again.
      The plain port (this page, <b id="plain-port">8787</b>) is Docker's: change it in <code>docker-compose.yml</code>
      (<code>"8080:8787"</code>, then open this page on 8080 and update the bridge address on devices that use it).
      From outside your home: <b>Remote access</b> → port forwarded on your router.</p>
    <h3>Pairing</h3>
    <div class="grid">
      <div><label>Who can pair a device from outside your home</label><select name="pair_outside">
        <option value="invited">Only invited people (your own devices pair at home)</option>
        <option value="everyone">Everyone with a key, your own devices too</option>
        <option value="nobody">Nobody: every device pairs at home, invites included</option></select></div>
    </div>
    <p class="hint">Paired devices keep connecting from anywhere whatever you pick here; this only decides where a
      new device can pair (or redeem an invite code). Revoke a device under <b>Devices</b>.</p>
    <h3>Certificates (the bridge's own authority, all local)</h3>
    <div class="grid">
      <div><label>Lifetime of new certificates (years, 1–10)</label><input name="cert_years" type="number" min="1" max="10"></div>
      <div><label>Renew the bridge's certificate this long before its end (days)</label><input name="cert_renew_days" type="number" min="7" max="1825"></div>
    </div>
    <p class="hint">Applies to certificates made from now on (paired devices, the bridge's own, signed requests);
      existing ones keep their dates. Devices stay paired until you revoke them, whatever their end date.</p>
    <h3>Bridge</h3>
    <div class="grid">
      <div><label>Intro/credits: check the whole library every (hours, 0 = off)</label><input name="detect_sweep_hours" type="number" min="0" max="168"></div>
      <div><label>Library scan (pictures and details) every day at (HH:MM, or off)</label><input name="metadata_scan_time" placeholder="03:30"></div>
      <div><label>Fill missing posters and plots from TMDB</label><select name="artfill"><option value="on">On</option><option value="off">Off</option></select></div>
      <div><label>Music: Made for you (Daily Mix, Discover Weekly, Release Radar, On Repeat), built from your library</label><select name="music_mixes"><option value="on">On</option><option value="off">Off</option></select></div>
      <div><label>App updates for your devices come from</label><select name="app_updates_source">
        <option value="both">The bridge's update zip and GitHub Releases (the newest)</option>
        <option value="bridge">Only the bridge's update zip</option>
        <option value="github">Only GitHub Releases</option>
        <option value="off">Nowhere: no app updates are offered</option></select></div>
      <div><label>Hold back app updates for</label><input type="hidden" name="app_updates_hold">
        <div id="hold" style="display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px"></div></div>
      <div><label>Check GitHub for new apps every 6 hours</label><select name="app_updates_auto"><option value="on">On</option><option value="off">Off (only when you press Check)</option></select></div>
    </div>
    <h3>Streaming quality (transcoding for slow connections)</h3>
    <div class="grid">
      <div><label>Away from home (mobile data, a friend's Wi-Fi)</label><select name="transcode_away">
        <option value="original">The original file (no transcoding)</option>
        <option value="8000">8 Mbit/s (1080p)</option>
        <option value="4000">4 Mbit/s (1080p)</option>
        <option value="2000">2 Mbit/s (720p)</option>
        <option value="1000">1 Mbit/s (480p)</option></select></div>
      <div><label>At home</label><select name="transcode_home">
        <option value="original">The original file (no transcoding)</option>
        <option value="8000">8 Mbit/s (1080p)</option>
        <option value="4000">4 Mbit/s (1080p)</option>
        <option value="2000">2 Mbit/s (720p)</option>
        <option value="1000">1 Mbit/s (480p)</option></select></div>
    </div>
    <p class="hint">The bridge's ffmpeg makes a smaller copy while you watch (H.264 + stereo, HDR as normal colours),
      using the bridge's processor: about one core per film at 1080p. Every app follows this (the TV box, TV, phone,
      tablet, Windows, Linux). Subtitles inside the file aren't carried over; downloaded ones are.</p>
    <h3>TV boxes (streamincOS)</h3>
    <div class="grid">
      <div><label>System and security updates</label><select name="box_os_updates">
        <option value="restart">Install, restart by itself when an update needs it</option>
        <option value="install">Install, never restart by itself (the box's menu offers it)</option>
        <option value="off">Off (only from the box's menu: Update the system)</option></select></div>
      <div><label>Every day at (HH:MM, box time; up to 3 hours later if the box was off)</label><input name="box_os_update_time" placeholder="04:00"></div>
      <div><label>Protected system (read-only while the box runs, like LibreELEC)</label><select name="box_protect">
        <option value="keep">Leave each box as it is</option>
        <option value="on">On (streamincOS image only: needs its data partition)</option>
        <option value="off">Off (so you can change the system yourself, e.g. over SSH)</option></select></div>
      <div><label>TV picture (the box's screen resolution)</label><select name="box_screen">
        <option value="keep">Leave each box as it is (1080p when installed)</option>
        <option value="1080p">1080p (smooth on 4K TVs too: the TV upscales)</option>
        <option value="2160p">4K (2160p, 60 Hz; a Pi 4 or 5 and a 4K TV)</option>
        <option value="720p">720p</option>
        <option value="auto">The TV's own resolution</option></select></div>
      <div><label>A protection or screen change takes effect</label><select name="box_protect_restart">
        <option value="next">At the box's next restart (you choose when)</option>
        <option value="now">Right away: the box restarts by itself (stops what is playing)</option></select></div>
      <div><label>Can't reach the bridge: try again every (seconds)</label><input name="box_retry_seconds" type="number" min="5" max="600"></div>
      <div><label>Pictures kept on the box (GB)</label><input name="box_cache_gb" type="number" min="1" max="100"></div>
      <div><label>Details kept on the box (days)</label><input name="box_details_days" type="number" min="1" max="60"></div>
      <div><label>Screensaver after (minutes without the remote; 0 = off)</label><input name="box_screensaver" type="number" min="0" max="240"></div>
      <div><label>When the player's sleep timer ends</label><select name="box_sleep_tv">
        <option value="standby">Stop, and turn the TV off too (HDMI-CEC)</option>
        <option value="keep">Only stop playing</option></select></div>
      <div><label>TV refresh rate while a film, episode or channel plays</label><select name="box_refresh">
        <option value="match">Match the video (23.976 / 24 / 25 / 50 / 59.94 Hz: smooth motion, no judder)</option>
        <option value="off">Leave the TV as it is</option></select></div>
      <div><label>A calm blue tint over the pictures behind the pages</label><select name="box_tint">
        <option value="on">On</option><option value="off">Off: the usual navy</option></select></div>
      <div><label>Motion (pages fade in and out)</label><select name="box_motion">
        <option value="on">On</option><option value="off">Off: plain and quick</option></select></div>
      <div><label>A soft tap sound on each press of the remote (through the TV)</label><select name="box_sounds">
        <option value="on">On</option><option value="off">Off</option></select></div>
      <div><label>Welcome (&quot;Good evening, …&quot; on Home)</label><select name="box_welcome">
        <option value="on">On</option><option value="off">Off</option></select></div>
    </div>
    <h3 style="margin-top:18px">streamincOS v2.0 features</h3>
    <p class="hint">Each v2.0 feature of the TV box can be switched off here, for every box. Unticked = off.</p>
    <input type="hidden" name="box_off">
    <div class="feats"><fieldset class="feat"><legend>Home</legend><label><input type="checkbox" data-feat="hstatus" checked> A calm news line beside the greeting</label><label><input type="checkbox" data-feat="hupnew" checked> New episodes for you row</label><label><input type="checkbox" data-feat="hbecause" checked> Because you watched… row</label><label><input type="checkbox" data-feat="htonight" checked> Start now, see when it ends row</label><label><input type="checkbox" data-feat="hhave" checked> ✓ / ↓ marks on posters</label><label><input type="checkbox" data-feat="hedit" checked> Edit Home (hide and move rows)</label></fieldset><fieldset class="feat"><legend>Details</legend><label><input type="checkbox" data-feat="dends" checked> When it ends</label><label><input type="checkbox" data-feat="dwho" checked> Who at home has seen it</label><label><input type="checkbox" data-feat="dprev" checked> Where you left off</label><label><input type="checkbox" data-feat="dget" checked> ↓ Get it when not on your server</label><label><input type="checkbox" data-feat="dver" checked> Versions and extras</label><label><input type="checkbox" data-feat="dcoll" checked> Part of a collection</label><label><input type="checkbox" data-feat="rate" checked> Rate it yourself</label><label><input type="checkbox" data-feat="pdel" checked> ⋯ More (Delete for the owner)</label></fieldset><fieldset class="feat"><legend>Episodes</legend><label><input type="checkbox" data-feat="enext" checked> Up next card</label><label><input type="checkbox" data-feat="espoil" checked> No spoilers</label><label><input type="checkbox" data-feat="eair" checked> Air dates</label></fieldset><fieldset class="feat"><legend>Player</legend><label><input type="checkbox" data-feat="pchapn" checked> Chapter names</label><label><input type="checkbox" data-feat="pnight" checked> Night sound</label><label><input type="checkbox" data-feat="phand" checked> Continue on another screen</label><label><input type="checkbox" data-feat="pmoment" checked> Save this moment</label><label><input type="checkbox" data-feat="pstill" checked> Still watching?</label></fieldset><fieldset class="feat"><legend>Live TV</legend><label><input type="checkbox" data-feat="lcat" checked> Channel groups</label><label><input type="checkbox" data-feat="lgenre" checked> Colour by kind</label><label><input type="checkbox" data-feat="lmore" checked> Programme card</label><label><input type="checkbox" data-feat="lrec" checked> Record to your server</label></fieldset><fieldset class="feat"><legend>What to watch</legend><label><input type="checkbox" data-feat="wpick" checked> Pick for me</label></fieldset><fieldset class="feat"><legend>Downloads</legend><label><input type="checkbox" data-feat="dreq" checked> Your requests</label><label><input type="checkbox" data-feat="dstat" checked> Speeds and seeding</label></fieldset><fieldset class="feat"><legend>Search</legend><label><input type="checkbox" data-feat="srecent" checked> Recent searches</label></fieldset><fieldset class="feat"><legend>Person</legend><label><input type="checkbox" data-feat="pown" checked> On your server first</label><label><input type="checkbox" data-feat="pseen" checked> You've seen N</label></fieldset></div>
    <p class="hint">HDR films and series play in normal colours (tone-mapped to SDR): the box's display server can't
      switch the TV into HDR yet. Boxes apply the protection and screen settings within 15 minutes of picking them up; each box writes its state
      (now / from the next start) to the activity log. With protection on, updates still reach the real system
      disk. Changing the system yourself: set Off, restart the box, make the change, then set On.</p>
    <h3>Activity log</h3>
    <div class="row">
      <select id="act-source" style="width:auto" onchange="activityLoad()"><option value="">Everything</option></select>
      <select id="act-kind" style="width:auto" onchange="activityLoad()"><option value="">All kinds</option>
        <option>bridge</option><option>certificates</option><option>devices</option><option>users</option>
        <option>settings</option><option>detection</option><option>metadata</option><option>updates</option>
        <option>connection</option><option>protection</option><option>screen</option></select>
      <select id="act-level" style="width:auto" onchange="activityLoad()"><option value="">Any level</option><option value="warning">Warnings</option><option value="error">Errors</option></select>
      <button type="button" onclick="activityLoad()">Refresh</button><span class="msg" id="m-act"></span>
    </div>
    <div id="activity" style="max-height:480px;overflow:auto"></div>
  </section>

  <section>
    <h2>Playback log</h2>
    <p class="hint">If a movie stops early, press this right after: it shows what the bridge sent (the file, its size,
      how much was sent and how each stream ended) and what the apps reported.</p>
    <div class="row"><button type="button" onclick="playlog()">Show playback log</button><span class="msg" id="m-playlog"></span></div>
    <pre id="playlog" style="white-space:pre-wrap;font-size:12px;max-height:420px;overflow:auto"></pre>
  </section>

  <section>
    <h2>Security</h2>
    <p class="hint">Optional on a home network. If you set a key, enter the same one in the TV app, and this page will ask for it.</p>
    <div class="grid"><div class="secret full"><label>Bridge API key</label><input name="api_key" type="password" placeholder="leave empty = no key"><button type="button" onclick="peek(this)">show</button></div></div>
  </section>

  <div class="sticky row"><button class="primary" onclick="save()">Save settings</button><span class="msg" id="m-save"></span></div>
  </form>
</main>
<script>
const REGIONS = {US:"United States",GB:"United Kingdom",CA:"Canada",AU:"Australia",IE:"Ireland",DE:"Germany",
 AT:"Austria",CH:"Switzerland",FR:"France",BE:"Belgium",NL:"Netherlands",IT:"Italy",ES:"Spain",PT:"Portugal",
 RO:"Romania",MD:"Moldova",HU:"Hungary",PL:"Poland",CZ:"Czechia",SK:"Slovakia",BG:"Bulgaria",GR:"Greece",
 HR:"Croatia",RS:"Serbia",SI:"Slovenia",SE:"Sweden",NO:"Norway",DK:"Denmark",FI:"Finland",TR:"Türkiye",
 UA:"Ukraine",IL:"Israel",IN:"India",JP:"Japan",KR:"South Korea",BR:"Brazil",MX:"Mexico",AR:"Argentina",
 ZA:"South Africa",NZ:"New Zealand"};
const LANGS = {"en-US":"English","ro-RO":"Română","de-DE":"Deutsch","fr-FR":"Français","es-ES":"Español",
 "it-IT":"Italiano","pt-PT":"Português","pt-BR":"Português (BR)","nl-NL":"Nederlands","pl-PL":"Polski",
 "hu-HU":"Magyar","cs-CZ":"Čeština","bg-BG":"Български","el-GR":"Ελληνικά","tr-TR":"Türkçe","ru-RU":"Русский",
 "uk-UA":"Українська","sv-SE":"Svenska","da-DK":"Dansk","fi-FI":"Suomi","no-NO":"Norsk","ja-JP":"日本語","ko-KR":"한국어"};
const $ = s => document.querySelector(s);
const F = () => $("#form");
let key = "";
try { key = localStorage.getItem("bridgeKey") || ""; } catch(e) {}

function fill(sel, map, val){ sel.innerHTML = Object.entries(map).map(([k,v]) =>
  `<option value="${k}">${v} (${k})</option>`).join(""); if(val){ if(!map[val]) sel.add(new Option(val,val)); sel.value = val; } }

async function api(method, path, body){
  const r = await fetch(path, {method, headers: {"Content-Type":"application/json", "X-Api-Key": key},
    body: body ? JSON.stringify(body) : undefined});
  if (r.status === 401){ $("#auth").hidden = false; throw new Error("Bridge key required"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || ("HTTP " + r.status));
  return data;
}
function values(){
  F().elements.box_off.value = [...document.querySelectorAll("input[data-feat]")].filter(c => !c.checked).map(c => c.dataset.feat).join(",");
  const v = {}; for (const el of F().elements) if (el.name) v[el.name] = el.value;
  v.romanian_sources = [...document.querySelectorAll("input.ro:checked")].map(c => c.value).join(",");
  v.path_mappings = v.path_mappings.split("\n").map(l => l.trim()).filter(Boolean)
    .map(l => l.split("=").map(x => x.trim()).join("=")).join(";");
  return v;
}
function setOptions(name, list, current){
  const sel = F().elements[name]; const cur = current ?? sel.value;
  sel.innerHTML = `<option value="">First one</option>` + list.map(x => `<option>${x}</option>`).join("");
  if (cur && !list.includes(cur)) sel.add(new Option(cur, cur));
  sel.value = cur || "";
}
function peek(btn){ const i = btn.previousElementSibling; i.type = i.type === "password" ? "text" : "password";
  btn.textContent = i.type === "password" ? "show" : "hide"; }
function useKey(){ key = $("#authkey").value; try { localStorage.setItem("bridgeKey", key); } catch(e) {} load(); }
function badge(id, ok, text){ const b = $("#b-"+id); if (!b) return; b.className = "badge " + (ok ? "ok" : "bad"); b.textContent = text; }

async function load(){
  try {
    const r = await api("GET", "/api/config"); const {values: v, configFile} = r;
    $("#auth").hidden = true; $("#cfgfile").textContent = configFile;
    for (const el of F().elements) if (el.name && v[el.name] !== undefined && el.tagName !== "SELECT") el.value = v[el.name];
    F().elements.auto_detect.value = (v.auto_detect || "on").toLowerCase() === "off" ? "off" : "on";
    F().elements.quality_range.value = v.quality_range || "720-1080";
    const ro = (v.romanian_sources || "").split(",");
    document.querySelectorAll("input.ro").forEach(c => c.checked = ro.includes(c.value));
    F().elements.path_mappings.value = (v.path_mappings || "").split(";").filter(Boolean).join("\n").replaceAll("=", " = ");
    fill($("#region"), REGIONS, v.tmdb_region || "US"); fill($("#lang"), LANGS, v.tmdb_language || "en-US");
    setOptions("radarr_root", [], v.radarr_root); setOptions("radarr_profile", [], v.radarr_profile);
    setOptions("sonarr_root", [], v.sonarr_root); setOptions("sonarr_profile", [], v.sonarr_profile);
    for (const s of ["radarr","sonarr","qbittorrent"]) test(s, true);
    if (v.tmdb_key) test("tmdb", true);
    if (v.mdblist_key) test("mdblist", true);
    if (v.tvh_url) test("tvheadend", true);
    if (v.music_url) test("music", true);
    if (v.music_api_key) test("aurral", true);
    if (v.remote_host) remoteCheck();
    for (const n of ["artfill", "music_mixes", "app_updates_auto", "box_os_updates", "box_protect", "box_protect_restart", "box_screen", "box_sleep_tv", "box_refresh", "box_tint", "box_motion", "box_sounds", "box_welcome", "transcode_away", "transcode_home", "app_updates_source", "pair_outside"]) F().elements[n].value = v[n];
    const off = (v.box_off || "").split(",");
    for (const c of document.querySelectorAll("input[data-feat]")) c.checked = !off.includes(c.dataset.feat);
    holdDraw(v.app_updates_hold || "");
    $("#plain-port").textContent = location.port || (location.protocol === "https:" ? "443" : "80");
    homeRows = r.homeRows || []; homeRowsDraw();
    activityLoad();
  } catch(e) { $("#m-save").innerHTML = `<span class="bad">${e.message}</span>`; }
}
async function test(svc, quiet){
  const m = $("#m-"+svc); if(!quiet) m.innerHTML = "Testing…";
  try {
    const r = await api("POST", "/api/config/test/" + svc, values());
    if (r.ok){
      m.innerHTML = `<span class="ok">✓ ${r.message}</span>`; badge(svc, true, "connected");
      if (r.rootFolders){ setOptions(svc+"_root", r.rootFolders); setOptions(svc+"_profile", r.profiles); }
      if (r.sources) $("#subs-result").innerHTML = `<table>` + r.sources.map(x => `<tr><td>${x.ok ? "✓" : "✗"}</td>
        <td>${x.name}</td><td>${x.ok ? x.count + " Romanian subtitles" : `<span class="bad">${x.error}</span>`}</td></tr>`).join("") + `</table>`;
    } else if (quiet && r.error.startsWith("Enter")) {
      m.textContent = ""; const b = $("#b-"+svc); b.className = "badge"; b.textContent = svc === "tmdb" ? "optional" : "not set";
    } else { m.innerHTML = `<span class="bad">✗ ${r.error}</span>`; badge(svc, false, "not working"); }
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function save(){
  const m = $("#m-save"); m.textContent = "Saving…";
  try {
    const v = values(); await api("POST", "/api/config", v);
    if (v.api_key !== key){ key = v.api_key; try { localStorage.setItem("bridgeKey", key); } catch(e) {} }
    m.innerHTML = `<span class="ok">✓ Saved. Active immediately, no restart needed.</span>`;
    activityLoad();
    pathcheck(); safety();
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function pathcheck(){
  const m = $("#m-paths"); m.textContent = "Checking…";
  try {
    const r = await api("GET", "/api/config/pathcheck");
    const bad = r.checks.filter(c => !c.exists);
    if (!r.checks.length){ m.innerHTML = `<span class="warn">No files to check yet (nothing downloaded, or services not connected).</span>`; }
    else if (bad.length){ m.innerHTML = `<span class="bad">✗ ${bad.length} of ${r.checks.length} files not visible. Fix the folder mappings or the volumes in docker-compose.</span>`; badge("paths", false, "problem"); }
    else { m.innerHTML = `<span class="ok">✓ The bridge can read your files.</span>`; badge("paths", true, "ok"); }
    $("#paths").innerHTML =
      (r.hints && r.hints.length ? `<div class="fix"><b>What to do</b><ul>` + r.hints.map(h => `<li>${h}</li>`).join("") + `</ul></div>` : "")
      + (r.checks.length ? `<table>` + r.checks.map(c => `<tr><td>${c.exists ? "✓" : "✗"}</td>
      <td>${c.source}${c.why ? ` · <span class="bad">${c.why}</span>` : ""}<br><span style="color:var(--muted)">reported: ${c.remote}<br>looked at: ${c.local}</span></td></tr>`).join("") + `</table>` : "")
      + (r.errors.length ? `<p class="msg bad">${r.errors.join("<br>")}</p>` : "")
      + `<p class="hint" style="margin-top:10px">Folders mounted into the bridge (from docker-compose volumes): ` +
        (r.visibleFolders.map(f => `<code>${f.path}</code> ${f.entries === 0 ? '<span class="bad">(empty)</span>' : f.entries < 0 ? '<span class="bad">(no permission)</span>' : `(${f.entries} items)`}`).join("&nbsp; ") || '<span class="bad">none. Add volume lines in docker-compose.yml</span>') + `</p>`;
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function playlog(){
  try {
    const d = await api("GET", "/api/diag/playback");
    const mb = n => n == null ? "?" : (n/1048576).toFixed(1) + " MB";
    const t = ms => { if (ms == null) return "?"; const s = Math.floor(ms/1000); return Math.floor(s/3600) + ":" + String(Math.floor(s/60)%60).padStart(2,"0") + ":" + String(s%60).padStart(2,"0"); };
    $("#playlog").textContent = d.entries.map(e => e.type === "player"
      ? `${e.at}  APP ${e.device || ""}: ${e.title || (e.kind + " " + e.id)} stopped at ${t(e.positionMs)} of ${t(e.durationMs)}: ${e.reason || ""}`
      : `${e.at}  ${e.file}  range ${e.range || "all"}  sent ${mb(e.sent)} in ${e.seconds ?? "…"} s  → ${e.end}` +
        `  (Radarr/Sonarr size ${mb(e.reportedSize)}, on disk ${mb(e.diskSize)})`).join("\n") || "Nothing played since the bridge started.";
    $("#m-playlog").textContent = "";
  } catch(e){ $("#m-playlog").innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function safety(){
  const m = $("#m-safety"); m.textContent = "Checking…";
  try {
    const r = await api("GET", "/api/config/safety");
    const bad = r.checks.filter(c => !c.ok && !c.warnOnly), warn = r.checks.filter(c => !c.ok && c.warnOnly);
    if (!r.checks.length) m.innerHTML = `<span class="warn">Connect Radarr, Sonarr and qBittorrent first.</span>`;
    else if (bad.length){ m.innerHTML = `<span class="bad">✗ ${bad.length} setting(s) can remove your downloads</span>`; badge("safety", false, "fix needed"); }
    else if (warn.length){ m.innerHTML = `<span class="warn">✓ Safe, with a note below</span>`; badge("safety", true, "safe"); }
    else { m.innerHTML = `<span class="ok">✓ Downloads stay on disk and keep seeding</span>`; badge("safety", true, "safe"); }
    $("#safety").innerHTML = (r.checks.length ? `<table>` + r.checks.map(c => `<tr><td>${c.ok ? "✓" : (c.warnOnly ? "!" : "✗")}</td>
      <td><b>${c.app}</b> · ${c.setting}${c.detail ? ` <span style="color:var(--muted)">(${c.detail})</span>` : ""}
      ${c.ok ? "" : `<br><span class="${c.warnOnly ? "warn" : "bad"}">${c.fix}</span>`}</td></tr>`).join("") + `</table>` : "")
      + (r.errors.length ? `<p class="msg bad">${r.errors.join("<br>")}</p>` : "");
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
function when(t){ return t ? new Date(t * 1000).toLocaleDateString() : "never"; }
function esc(x){ return String(x ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]); }
$("#inv-kind").addEventListener("change", e => { $("#inv-req").checked = e.target.value !== "kids"; });
async function users(){
  try {
    const r = await api("GET", "/api/users");
    const active = r.users.filter(u => !u.revoked && !u.expired).length;
    if (r.users.length || r.invites.length) badge("users", true, active + " user" + (active === 1 ? "" : "s"));
    const inv = r.invites.filter(i => i.active);
    const others = id => r.users.filter(o => o.id !== id).map(o => `<option value="${o.id}">${esc(o.name)}</option>`).join("");
    $("#users").innerHTML =
      (r.users.length ? `<h3>Users</h3><table>` + r.users.map(u => `<tr>
        <td>${u.revoked ? "✗" : u.expired ? "⌛" : "✓"}</td>
        <td><b style="font-size:17px">${esc(u.name)}</b> · ${u.kind === "kids" ? "Kids" : "Standard"}
          · ${u.devices.length} device${u.devices.length === 1 ? "" : "s"} · last seen ${when(u.lastSeen)} · access ends ${when(u.expires)}
          ${u.devices.length ? `<br><span style="color:var(--muted)">${u.devices.map(d => esc(d.device || "device")).join(" · ")}</span>` : ""}
          <br>${u.code && !u.revoked ? `Invite code <code style="font-size:16px">${esc(u.code)}</code> (for all ${esc(u.name)}'s devices)
            · <a href="${esc(u.link)}" target="_blank">${esc(u.link)}</a>
            ${r.remoteAddress ? `<div class="hint">From outside: in the streaminc app, address <b>${esc(r.remoteAddress)}</b> + this code</div>` : ""}`
            : (u.revoked ? "" : `<span style="color:var(--muted)">No invite code yet: </span>`)}
          ${u.revoked ? "" : `<button type="button" onclick="newCode('${u.id}', ${!!u.code})">${u.code ? "New code" : "Make invite code"}</button>`}
          <br><select onchange="setUser('${u.id}', {kind: this.value})"><option value="standard"${u.kind === "standard" ? " selected" : ""}>Standard</option><option value="kids"${u.kind === "kids" ? " selected" : ""}>Kids</option></select>
          <label class="check"><input type="checkbox"${u.canRequest ? " checked" : ""} onchange="setUser('${u.id}', {canRequest: this.checked})"> Download &amp; request</label>
          <label class="check"><input type="checkbox"${u.liveTv ? " checked" : ""} onchange="setUser('${u.id}', {liveTv: this.checked})"> Live TV</label>
          <label class="check"><input type="checkbox"${u.music ? " checked" : ""} onchange="setUser('${u.id}', {music: this.checked})"> Music</label>
          ${r.users.length > 1 ? `<br><select id="merge-${u.id}"><option value="">Merge into…</option>${others(u.id)}</select>
            <button type="button" onclick="mergeUser('${u.id}', '${esc(u.name)}')">Merge</button>` : ""}</td>
        <td><button type="button" onclick="setUser('${u.id}', {revoked: ${!u.revoked}})">${u.revoked ? "Restore" : "Revoke"}</button></td></tr>`).join("") + `</table>` : "")
      + (inv.length ? `<h3>Older invites (each makes a new user)</h3><table>` + inv.map(i => `<tr><td><code style="font-size:16px">${esc(i.code)}</code></td>
        <td>${esc(i.name) || "—"} · ${i.kind === "kids" ? "Kids" : "Standard"} · ${i.usesLeft} use(s) left · until ${when(i.validUntil)}<br>
        <a href="${esc(i.link)}" target="_blank">${esc(i.link)}</a></td>
        <td><button type="button" onclick="cancelInvite('${esc(i.code)}')">Cancel</button></td></tr>`).join("") + `</table>` : "")
      + ((r.merged || []).length ? `<p class="hint">Merged (kept, hidden): ${r.merged.map(m => esc(m.name)).join(", ")}</p>` : "")
      + (r.ownerKeySet ? "" : `<p class="msg warn">No bridge API key is set: anyone on your network has full access. Set one above.</p>`);
  } catch(e){ $("#m-users").innerHTML = `<span class="bad">${e.message}</span>`; }
}
async function devices(){
  try {
    const r = await api("GET", "/api/devices");
    $("#sec-port").textContent = r.port; $("#sec-fp").textContent = r.caShort; caPem = r.ca || "";
    badge("secure", r.running, r.running ? "on" : "not running");
    $("#devices").innerHTML = (r.error ? `<p class="msg bad">${esc(r.error)}</p>` : "") +
      (r.devices.length ? `<table>` + r.devices.map(d => `<tr><td>${d.revoked ? "✗" : "✓"}</td>
        <td><b>${esc(d.name)}</b> · ${d.fromCsr ? (d.kind === "server" ? "Server certificate" : "Client certificate") + (d.names && d.names.length ? " · " + esc(d.names.join(", ")) : "") : esc(d.ownerName)}<br><span style="color:var(--muted)">${d.fromCsr ? "signed" : "paired"} ${when(d.issued)}${d.expires ? " · until " + when(d.expires) : ""}</span></td>
        <td><button type="button" onclick="setDevice('${d.serial}', ${!d.revoked})">${d.revoked ? "Restore" : "Revoke"}</button></td></tr>`).join("") + `</table>`
        : `<p class="hint">No devices paired yet. Update the Streaminc app: it pairs by itself.</p>`);
  } catch(e){ $("#devices").innerHTML = `<p class="msg bad">${esc(e.message)}</p>`; }
}
function showApps(r){
  badge("apps", r.ok !== false, r.ok === false ? "problem" : (r.repo ? "on" : "off"));
  const names = {tv: "Android TV", phone: "Phone", tablet: "Tablet", windows: "Windows (zip)", windowsSetup: "Windows", linux: "Linux", pi: "streaminc box (Pi)"};
  const src = {both: "the update zip and GitHub (the newest)", bridge: "only the update zip", github: "only GitHub", off: "nowhere (off)"};
  $("#apps").innerHTML = `<p class="hint">${r.checked ? "Last check " + new Date(r.checked * 1000).toLocaleString() + ": " : ""}${esc(r.message)}${r.release ? " (" + esc(r.release) + ")" : ""}`
    + (r.source ? `<br>Offered from ${src[r.source] || esc(r.source)}${(r.hold || []).length ? "; held back: " + r.hold.map(h => esc(HOLD[h] || h)).join(", ") : ""}.` : "") + `</p>`
    + `<table>` + Object.entries(r.apps || {}).map(([k, a]) => `<tr><td>${esc(names[k] || k)}</td><td>${esc(a.versionName)}</td></tr>`).join("") + `</table>`;
}
async function metaStatus(){
  try {
    const m = await api("GET", "/api/metadata/status");
    const b = document.getElementById("b-meta"), el = document.getElementById("meta-status");
    if (!m.enabled) { b.textContent = "off"; el.textContent = "The metadata folder couldn't be made (is /config writable?)."; return; }
    b.textContent = m.running ? "scanning" : (m.at ? "ready" : "waiting");
    const when = m.at ? new Date(m.at * 1000).toLocaleString() : "not yet";
    el.textContent = (m.running ? `Scanning: ${m.done} of ${m.total} titles · ` : `Last scan: ${when} · `) +
      `${m.pictures} pictures fetched since the bridge started` + (m.error ? ` · ${m.error}` : "");
    if (m.running) setTimeout(metaStatus, 3000);
  } catch(e) {}
}
async function metaScan(){ try { await api("POST", "/api/metadata/scan"); } catch(e){} setTimeout(metaStatus, 500); }
async function appsStatus(){ try { showApps(await api("GET", "/api/apps/status")); } catch(e){} }
async function appsCheck(){ $("#apps").innerHTML = `<p class="hint">Checking GitHub…</p>`;
  try { await save(); showApps(await api("POST", "/api/apps/check")); } catch(e){ $("#apps").innerHTML = `<p class="msg bad">${esc(e.message)}</p>`; } }
let caPem = "";
function saveFile(name, text){
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], {type: "application/x-pem-file"}));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function downloadCa(){ if (caPem) saveFile("streaminc-ca.pem", caPem); }
async function signCsr(){
  const m = $("#m-csr"); m.textContent = "Signing…";
  try {
    const r = await api("POST", "/api/certificates/sign", {csr: $("#csr-pem").value, kind: $("#csr-kind").value,
      name: $("#csr-name").value, days: parseInt($("#csr-days").value || "3650", 10),
      hosts: $("#csr-hosts").value.split(",").map(x => x.trim()).filter(Boolean)});
    const file = (r.name || "certificate").replace(/[^A-Za-z0-9._-]+/g, "-") + ".pem";
    saveFile(file, r.chain);
    m.innerHTML = `<span class="ok">✓ Signed: ${esc(file)} downloaded (certificate + CA), until ${new Date(r.expires * 1000).toLocaleDateString()}</span>`;
    $("#csr-pem").value = ""; devices();
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${esc(e.message)}</span>`; }
}
const HOLD = {tv: "Android TV", phone: "Phone", tablet: "Tablet", windowsSetup: "Windows", windows: "Windows (zip)", linux: "Linux", pi: "TV box"};
function holdDraw(value){
  const on = value.split(",");
  $("#hold").innerHTML = Object.entries(HOLD).map(([k, n]) => `<label style="display:flex;gap:6px;align-items:center;margin:0">
    <input type="checkbox" class="hold" value="${k}" style="width:auto" ${on.includes(k) ? "checked" : ""} onchange="holdSet()">${n}</label>`).join("");
  holdSet();
}
function holdSet(){ F().elements.app_updates_hold.value = [...document.querySelectorAll("input.hold:checked")].map(c => c.value).join(","); }
let homeRows = [];
function homeRowsDraw(){
  F().elements.home_rows.value = homeRows.map(x => (x.shown ? "" : "-") + x.key).join(",");
  $("#home-rows").innerHTML = `<table>` + homeRows.map((x, i) => `<tr>
    <td style="width:2.5em;white-space:nowrap;color:var(--muted)">${i + 1}</td>
    <td><label style="display:flex;gap:8px;align-items:center;margin:0"><input type="checkbox" style="width:auto"
      ${x.shown ? "checked" : ""} onchange="homeRows[${i}].shown = this.checked; homeRowsDraw()">
      <span style="${x.shown ? "" : "color:var(--muted);text-decoration:line-through"}">${esc(x.label)}</span></label></td>
    <td style="white-space:nowrap"><button type="button" ${i ? "" : "disabled"} onclick="homeRowsMove(${i}, -1)">↑</button>
      <button type="button" ${i < homeRows.length - 1 ? "" : "disabled"} onclick="homeRowsMove(${i}, 1)">↓</button></td></tr>`).join("") + `</table>`;
}
function homeRowsMove(i, d){ const x = homeRows.splice(i, 1)[0]; homeRows.splice(i + d, 0, x); homeRowsDraw(); }
async function homeRowsReset(){
  try { homeRows = (await api("GET", "/api/home/rows/default")).rows; homeRowsDraw(); } catch(e){ alert(e.message); }
}
async function activityLoad(){
  const m = $("#m-act");
  try {
    const q = new URLSearchParams({source: $("#act-source").value, kind: $("#act-kind").value, level: $("#act-level").value});
    const r = await api("GET", "/api/log?" + q);
    const sel = $("#act-source"), cur = sel.value;
    sel.innerHTML = `<option value="">Everything</option>` + r.sources.map(x => `<option>${esc(x)}</option>`).join("");
    sel.value = cur;
    m.textContent = r.items.length ? `${r.items.length} shown, newest first` : "";
    $("#activity").innerHTML = r.items.length ? `<table>` + r.items.map(e => `<tr>
        <td style="white-space:nowrap">${new Date(e.at * 1000).toLocaleString()}</td>
        <td>${e.level === "info" ? "" : `<span class="bad">${e.level === "error" ? "✗" : "!"}</span>`}</td>
        <td><b>${esc(e.source)}</b> · ${esc(e.kind)}<br>${esc(e.text)}</td></tr>`).join("") + `</table>`
      : `<p class="hint">Nothing yet.</p>`;
  } catch(e){ m.innerHTML = `<span class="bad">${esc(e.message)}</span>`; }
}
async function setDevice(serial, revoked){ try { await api("PUT", "/api/devices/" + serial, {revoked}); devices(); } catch(e){ alert(e.message); } }
async function remoteCheck(){
  const m = $("#m-remote"); m.textContent = "Checking (up to 15 s)…";
  try {
    const r = await api("GET", "/api/remote/check");
    if (!r.host){ m.innerHTML = `<span class="warn">${esc(r.hint || "Enter your public name and save first.")}</span>`; return; }
    m.innerHTML = r.ok ? `<span class="ok">✓ Remote access works: ${esc(r.host)}:${r.port}</span>` : `<span class="bad">✗ Not working yet, see below</span>`;
    badge("remote", r.ok, r.ok ? "working" : "not working");
    $("#remote").innerHTML = `<table>` + r.steps.map(x => `<tr><td>${x.ok ? "✓" : "✗"}</td><td>${esc(x.what)}${x.fix ? `<br><span class="bad">${esc(x.fix)}</span>` : ""}</td></tr>`).join("")
      + (r.duckdns && r.duckdns.name ? `<tr><td>${r.duckdns.ok ? "✓" : "✗"}</td><td>DuckDNS ${esc(r.duckdns.name)}: ${esc(r.duckdns.message)}</td></tr>` : "")
      + (r.ddns && r.ddns.name ? `<tr><td>${r.ddns.ok ? "✓" : "✗"}</td><td>Your DDNS (${esc(r.ddns.name)}): ${esc(r.ddns.message)}</td></tr>` : "") + `</table>`;
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${esc(e.message)}</span>`; }
}
async function invite(){
  const m = $("#m-users"); m.textContent = "Adding…";
  try {
    const r = await api("POST", "/api/users", {name: $("#inv-name").value, kind: $("#inv-kind").value,
      canRequest: $("#inv-req").checked, liveTv: $("#inv-live").checked, music: $("#inv-music").checked,
      accessDays: +$("#inv-access").value || null});
    m.innerHTML = `<span class="ok">✓ ${esc(r.user.name)}'s invite code: <b>${esc(r.code)}</b>, for all their devices.</span>`;
    $("#inv-name").value = "";
    users();
  } catch(e){ m.innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function newCode(id, had){
  if (had && !confirm("Make a new code? The current code stops working (devices already in keep working).")) return;
  try { await api("POST", "/api/users/" + id + "/code"); users(); } catch(e){ $("#m-users").innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function mergeUser(id, name){
  const sel = $("#merge-" + id); const into = sel.value;
  if (!into) { alert("Choose the user to merge " + name + " into."); return; }
  const target = sel.options[sel.selectedIndex].text;
  if (!confirm(`Merge ${name} into ${target}? ${name}'s devices, profiles, Continue watching and Watched move to ${target}. Nothing is deleted.`)) return;
  try { await api("POST", "/api/users/" + id + "/merge", {into}); $("#m-users").innerHTML = `<span class="ok">✓ ${esc(name)} merged into ${esc(target)}</span>`; users(); devices(); }
  catch(e){ $("#m-users").innerHTML = `<span class="bad">✗ ${e.message}</span>`; }
}
async function cancelInvite(code){ try { await api("POST", "/api/invites/" + code + "/cancel"); users(); } catch(e){ $("#m-users").innerHTML = `<span class="bad">✗ ${e.message}</span>`; } }
async function setUser(id, changes){ try { await api("PUT", "/api/users/" + id, changes); users(); devices(); } catch(e){ $("#m-users").innerHTML = `<span class="bad">✗ ${e.message}</span>`; } }
load();
users();
appsStatus(); metaStatus();
devices();
setTimeout(safety, 1500);
</script>
</body>
</html>"""


def page() -> HTMLResponse:
    return HTMLResponse(HTML)
