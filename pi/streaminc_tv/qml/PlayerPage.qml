import QtQuick

// Playing a movie or an episode: mpv runs full screen on top (its own program); the remote goes to it.
// This screen shows behind it, saves where you are for every device, and offers the next episode at the end.
FocusScope {
    id: page
    property var target: ({})
    property real start: 0
    property var extra: ({})              // {year, overview} for the bar's Info
    property var next: null
    property int countdown: 0
    property string status: "Starting…"

    readonly property string preferredAudio: api.setting("audioLanguage") || (app.features.audioLanguage || "")
    // Settings → Subtitles: the language (e.g. ro) is shown by itself: the file's track, or one from the bridge.
    readonly property string subLang: ((api.setting("subtitleLanguages") || "ro,en").split(",")[0] || "").trim()
    // Subtitles from the bridge loaded in the player (track title -> the subtitle), and the one remembered for this
    // title: whatever ends up selected (picked, automatic, or switched to in the player) is remembered on the bridge.
    property var addedSubs: ({})
    property string savedSubId: ""
    function subTitle(s) { return (s.label || s.langName || "Subtitle") + " · " + (s.provider || "") }
    function addSub(s) {
        var m = addedSubs; m[subTitle(s)] = s; addedSubs = m
        player.command(["sub-add", api.relay("/api/subtitles/file/" + encodeURIComponent(s.id)), "select", subTitle(s), s.lang])
    }
    function remember(s) {
        if (!s || !s.id || s.id === savedSubId) return
        savedSubId = s.id
        app.send("PUT", "/api/subtitles/saved/" + target.kind + "/" + target.id,
                 { id: s.id, lang: s.lang, langName: s.langName, provider: s.provider, label: s.label, offset: s.offset || 0, off: false }, function () {}, function () {})
    }
    property string seenTracks: ""
    function followSelection() {
        if (player.tracks === seenTracks) return
        seenTracks = player.tracks
        var subs = JSON.parse(player.tracks).filter(function (t) { return t.type === "sub" && t.selected && t.external })
        if (subs.length && addedSubs[subs[0].title]) remember(addedSubs[subs[0].title])
    }
    property bool autoSubsDone: true
    // Watch & burn: its own stream. A slow connection (Control's streaming quality, at home / away): the bridge's
    // smaller copy (HLS), with the preferred audio language
    function streamPath() {
        var base = (target.burn ? "/stream/burn/" : "/stream/") + target.kind + "/" + target.id
        var rates = app.health.transcode || {}
        var kbps = (api.route === "away" ? rates.away : rates.home) || 0
        return kbps > 0 ? base + "/hls/" + kbps + (preferredAudio ? "." + preferredAudio.slice(0, 3).toLowerCase() : "") + "/index.m3u8" : base
    }

    // ---------------------------------------------------------------- skip intro / recap, Up next at the credits
    // What the bridge knows about this file (the file's chapters, your markers, automatic detection) goes to the
    // player: the intro is skipped by itself (or a Skip button, Settings → Intros), and at the credits a 10-second
    // "Up next" card starts the next episode.
    property var segs: null
    property var nextEp: null
    property bool segsSent: false
    property bool segsRetried: false
    readonly property string introMode: api.setting("introSkip") || "auto"
    readonly property bool autoNext: api.setting("autoNext") !== "0"
    function loadSegments() {
        var t = target
        var path = t.kind === "episode" ? "/api/episode/" + t.id + "/segments" + (t.parentTvdbId ? "?tvdb=" + t.parentTvdbId : "")
                                        : "/api/movie/" + t.id + "/segments"
        app.get(path, function (r) { if (page.target === t) { segs = r; segsSent = false; sendSegments() } }, function () {})
        if (t.kind === "episode" && !t.burn)
            app.get("/api/episode/" + t.id + "/next", function (r) {
                if (page.target === t) { nextEp = r && r.next && r.next.hasFile ? r.next : null; segsSent = false; sendSegments() }
            }, function () {})
    }
    function sendSegments() {
        if (segsSent || !segs || !player.running || !(player.duration > 0)) return
        segsSent = true
        var d = player.duration
        var ranges = []
        if (segs.recap) ranges.push({ s: segs.recap.startMs / 1000, e: segs.recap.endMs / 1000, label: "recap" })
        if (segs.intro) ranges.push({ s: segs.intro.startMs / 1000, e: segs.intro.endMs / 1000, label: "intro" })
        var credits = segs.creditsMs ? segs.creditsMs / 1000 : (segs.creditsBeforeEndMs ? d - segs.creditsBeforeEndMs / 1000 : 0)
        if (!(credits >= 60 && credits < d - 3)) credits = 0
        var n = nextEp
        var msg = { ranges: ranges, mode: introMode, autonext: autoNext }
        if (credits) msg.credits = credits
        if (n) msg.next = "S" + n.seasonNumber + "E" + n.episodeNumber + (n.title ? "  ·  " + n.title : "")
        player.command(["script-message-to", "streaminc", "streaminc-segments", JSON.stringify(msg)])
    }
    // Half way through a file the bridge hadn't analyzed yet: ask again (its season is usually done by then),
    // so the credits / Up next work this time already.
    function retrySegments() {
        if (segsRetried || !segs || segs.autoDetected || !(player.duration > 0) || player.position < player.duration / 2) return
        if (segs.creditsMs || segs.creditsBeforeEndMs) return
        segsRetried = true
        loadSegments()
    }
    function playNextNow() {
        if (!nextEp) return
        if (player.duration > 0) api.saveProgress(JSON.stringify(target), player.duration, player.duration)
        next = nextEp
        playNext()
    }

    function begin(from) {
        status = "Starting…"
        segs = null; nextEp = null; segsSent = false; segsRetried = false
        loadSegments()
        // The subtitle used last time for this title (kept on the bridge) comes along.
        app.get("/api/subtitles/saved/" + target.kind + "/" + target.id, function (r) { launch(from, r && r.saved) },
                function () { launch(from, null) })
    }
    function launch(from, saved) {
        var subs = []
        addedSubs = ({}); savedSubId = ""
        if (saved && !saved.off && saved.id) {
            var m = {}; m[subTitle(saved)] = saved; addedSubs = m; savedSubId = saved.id
            subs.push([api.relay("/api/subtitles/file/" + encodeURIComponent(saved.id) + (saved.offset ? "?offset=" + saved.offset : "")),
                       subTitle(saved), saved.lang || ""])
        }
        api.setSetting("playing", "1")
        // A subtitle you chose (or Off) for this title always wins over the automatic one.
        autoSubsDone = !subLang || !!(saved && (saved.off || saved.id))
        player.playFile(api.relay(streamPath()), from, target.title || "", api.mpvLanguages(preferredAudio), api.mpvLanguages(subLang), JSON.stringify(subs),
                        api.setting("hwdec") === "on" ? "auto-safe" : "no", JSON.stringify(extra || {}))
        status = "Playing " + (target.title || "")
    }
    function save() { if (player.duration > 0) api.saveProgress(JSON.stringify(target), player.position, player.duration) }

    Component.onCompleted: begin(start)
    Component.onDestruction: { if (player.running) player.stop() }
    Timer { interval: 15000; repeat: true; running: player.running; onTriggered: page.save() }

    // No subtitle in your language in the file: the best one from the bridge's services, loaded by itself
    // (like the TV app).
    function autoSubtitle() {
        if (autoSubsDone || !player.running || player.tracks === "[]") return
        autoSubsDone = true
        var subs = JSON.parse(player.tracks).filter(function (t) { return t.type === "sub" })
        for (var i = 0; i < subs.length; i++) if (api.sameLanguage(subs[i].lang, subLang)) return
        var t = target
        app.get("/api/subtitles/" + t.kind + "/" + t.id + "?langs=" + encodeURIComponent(subLang + ",en"), function (r) {
            var list = (r && r.subtitles) || []
            for (var j = 0; j < list.length; j++) {
                var s = list[j]
                if (!s.limited && api.sameLanguage(s.lang, subLang) && player.running && page.target === t) {
                    page.addSub(s)          // the first of the best service (the bridge's order), remembered
                    page.remember(s)
                    player.command(["show-text", "Subtitles: " + (s.langName || s.lang) + " · " + s.provider + " · " + (s.label || ""), 3000])
                    return
                }
            }
        }, function () {})
    }

    // Find more subtitles (the player's menu, or Menu on the remote): the bridge's services search, and the results
    // show as a menu over the playing movie; the chosen one is added at once and kept for every device.
    property var found: []
    function findSubtitles() {
        var t = target
        var langs = [subLang || "", "en"].concat(preferredAudio ? [preferredAudio] : []).filter(function (x) { return x }).join(",")
        app.get("/api/subtitles/" + t.kind + "/" + t.id + "?langs=" + encodeURIComponent(langs), function (r) {
            if (!player.running || page.target !== t) return
            found = (r && r.subtitles) || []
            if (!found.length && r && r.message) { player.command(["script-message-to", "streaminc", "streaminc-note", r.message]); return }
            var list = found.slice(0, 60).map(function (s) {
                return { id: s.id, label: s.provider + " · " + (s.langName || s.lang) + " · " + (s.label || "") + (s.limited ? " (limit reached)" : "") }
            })
            player.command(["script-message-to", "streaminc", "streaminc-results", JSON.stringify(list)])
        }, function (m) { player.command(["script-message-to", "streaminc", "streaminc-note", m]) })
    }
    function pickSubtitle(id) {
        var s = null
        for (var i = 0; i < found.length; i++) if (found[i].id === id) s = found[i]
        if (!s) return
        addSub(s)
        player.command(["script-message-to", "streaminc", "streaminc-note", "Subtitles: " + (s.langName || s.lang) + " · " + s.provider + " · " + (s.label || "")])
        remember(s)
    }
    Connections {
        target: player
        function onChanged() { if (!page.autoSubsDone) page.autoSubtitle(); page.followSelection(); page.sendSegments(); page.retrySegments() }
        function onAsked(what, arg) {
            if (what === "subtitles") page.findSubtitles()
            else if (what === "next") page.playNextNow()
            else if (what === "pick") page.pickSubtitle(arg)
        }
        function onFinished(reason, position, duration) {
            api.setSetting("playing", "")
            if (duration > 0) api.saveProgress(JSON.stringify(page.target), reason === "eof" ? duration : position, duration)
            if (page.target.burn)  // Watch & burn: watched (credits / 95%) → burned now; else kept 48 hours to resume
                app.send("POST", "/api/burn/" + page.target.kind + "/" + page.target.id + "/finished",
                         { positionMs: Math.round((reason === "eof" ? duration : position) * 1000), durationMs: Math.round(duration * 1000) },
                         function (r) { if (r && r.burned) app.toast("Watched: burned (deleted, nothing kept).") }, function () {})
            if (reason === "eof" && !page.target.burn && !app.sleeping) page.upNext()
            else if (reason === "error") { app.toast("This file can't be played right now."); app.back() }
            else app.back()
        }
    }

    // ---------------------------------------------------------------- next episode
    function upNext() {
        if (target.kind !== "episode") { app.back(); return }
        status = ""
        app.get("/api/episode/" + target.id + "/next", function (r) {
            var n = r && r.next
            if (!n || !n.hasFile) { app.back(); return }
            next = n; countdown = 10; nextTimer.restart(); nextBtns.focusFirst()
        }, function () { app.back() })
    }
    function playNext() {
        var n = next; next = null; nextTimer.stop()
        target = { kind: "episode", id: n.id, title: (n.seriesTitle ? n.seriesTitle + " · " : "") + "S" + n.seasonNumber + "E" + n.episodeNumber + (n.title ? " · " + n.title : ""),
                   poster: target.poster, parentTvdbId: n.tvdbId || target.parentTvdbId }
        begin(0)
        page.forceActiveFocus()
    }
    Timer { id: nextTimer; interval: 1000; repeat: true; onTriggered: { if (--page.countdown <= 0) page.playNext() } }

    Rectangle { anchors.fill: parent; color: "black" }
    Column {
        anchors.centerIn: parent; spacing: 20
        visible: page.next === null
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: page.status; color: Theme.muted; font.pixelSize: 34 }
        Text { anchors.horizontalCenter: parent.horizontalCenter; visible: !player.running; text: "Back: return"; color: Theme.muted; font.pixelSize: 24 }
    }
    focus: true
    Keys.onPressed: (e) => { if (Theme.isBack(e.key) && page.next === null) { if (player.running) player.stop(); else app.back(); e.accepted = true } }

    Rectangle {
        visible: page.next !== null
        anchors.fill: parent; color: Theme.navy950
        Column {
            anchors.centerIn: parent; spacing: 30
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Next episode in " + page.countdown; color: Theme.muted; font.pixelSize: 32 }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: page.next ? "S" + page.next.seasonNumber + "E" + page.next.episodeNumber + "  " + (page.next.title || "") : ""; color: Theme.textHi; font.pixelSize: 48; font.weight: Font.Bold }
            BtnRow {
                id: nextBtns; anchors.horizontalCenter: parent.horizontalCenter
                Btn { text: "▶  Play now"; primary: true; onClicked: page.playNext() }
                Btn { text: "Back"; onClicked: { nextTimer.stop(); page.next = null; app.back() } }
            }
        }
    }
}
