import QtQuick
import QtQuick.Controls

// A movie or a series: Play / Resume / Download & play, seasons and episodes, cast.
FocusScope {
    id: page
    property string kind: "movie"      // movie | series
    property int tmdbId: 0
    property int tvdbId: 0
    property var d: null               // MovieDetail / SeriesDetail
    property var meta: null
    property var status: null          // the movie's (or the chosen episode's) download status
    property var waiting: null         // target we wait for (Download & play)
    property int season: -1
    property int openAtEpisode: 0      // from an episode's page: its season is selected; OK opens the list on that episode
    property string error: ""

    function target() {
        return { kind: "movie", id: tmdbId, title: d ? d.title : "", poster: d ? d.poster : null, root: d ? d.rootFolder : null }
    }
    function extra(ep) {      // the year and the overview, for the player's Info
        if (ep) return { year: ep.airDate ? String(ep.airDate).slice(0, 4) : (d && d.year ? String(d.year) : ""), overview: ep.overview || "" }
        return { year: d && d.year ? String(d.year) : "", overview: d ? (d.overview || (meta ? meta.overview : "")) : "" }
    }
    function episodeTarget(ep) {
        return { kind: "episode", id: ep.id, title: (d ? d.title + " · " : "") + "S" + ep.seasonNumber + "E" + ep.episodeNumber + (ep.title ? " · " + ep.title : ""),
                 poster: d ? d.poster : null, parentTvdbId: d ? d.tvdbId : null }
    }
    function load() {
        error = ""
        if (kind === "movie") {
            app.get("/api/movie/" + tmdbId, function (m) { d = m; status = m.status; buttons.focusFirst() }, function (msg) { error = msg })
            app.get("/api/meta/movie/" + tmdbId, function (m) { meta = m }, function () {})
        } else {
            var path = tvdbId ? "/api/series/" + tvdbId : "/api/series/tmdb/" + tmdbId
            app.get(path, function (s) {
                d = s; if (s.tvdbId) tvdbId = s.tvdbId; if (s.tmdbId) tmdbId = s.tmdbId
                var ss = (s.seasons || []).filter(function (x) { return x.seasonNumber > 0 })
                if (season < 0) season = ss.length ? ss[0].seasonNumber : (s.seasons && s.seasons.length ? s.seasons[0].seasonNumber : 0)
                // Continue where you were: the season of the last episode in progress.
                Qt.callLater(page.focusTop)       // the buttons, or the seasons when a series has no buttons

                if (tmdbId) app.get("/api/meta/tv/" + tmdbId, function (m) { meta = m }, function () {})
            }, function (msg) { error = msg })
        }
    }
    Component.onCompleted: load()
    StackView.onActivated: { app.refreshWatch(); if (d && kind === "movie") app.get("/api/movie/" + tmdbId, function (m) { d = m; status = m.status }, function () {}) }

    // ---------------------------------------------------------------- v2.0: who at home, versions, your rating, More
    readonly property string watchKey: kind === "movie" ? "movie:" + tmdbId : "series:" + tvdbId
    property var household: []
    property var versions: null
    property string collLine: ""
    onDChanged: {
        if (!d) return
        if (app.on("dwho") && (kind === "movie" || tvdbId)) app.get("/api/watch/household?key=" + encodeURIComponent(watchKey), function (r) { page.household = r.people || [] }, function () {})
    }
    function whoLine() {
        return household.map(function (p) {
            return p.name + (p.watched ? " has seen it" : " is " + (p.progress >= 0.4 && p.progress <= 0.6 ? "half-way" : Theme.pct(p.progress) + " in"))
                 + (p.rate === 2 ? " · ♥♥ loved it" : p.rate === 1 ? " · 👍 liked it" : p.rate === 0 ? " · 👎 not for them" : "")
        }).join("   ·   ")
    }
    function versionLine() {
        var v = versions && versions.versions && versions.versions[0]; if (!v) return ""
        return [v.edition, v.resolution || v.quality, v.hdr, v.audio, v.size ? (v.size / 1e9).toFixed(1) + " GB" : "",
                (v.languages || []).slice(0, 3).join(", ")].filter(function (x) { return x }).join("  ·  ")
    }
    // your own rating: 👍 I like it, ♥♥ love it, 👎 not for me (kept per profile; Because you watched follows it)
    readonly property var myRate: { var r = (app.watchDoc.rates || {})[watchKey]; return r ? r.r : null }
    function rate() {
        var next = myRate === null || myRate === undefined ? 1 : myRate === 1 ? 2 : myRate === 2 ? 0 : null
        var body = { rates: {} }; body.rates[watchKey] = { r: next, at: Date.now() }
        app.send("PUT", "/api/watch", body, function (d) { if (d) app.watchDoc = d }, function (m) { app.toast(m) })
        app.toast(next === 1 ? "👍 You like it" : next === 2 ? "♥♥ You love it" : next === 0 ? "👎 Not for you: it won't lead your suggestions" : "Rating cleared")
    }
    // "where you left off": the last episode you watched, in a sentence (you've seen it: no spoilers)
    function leftOff() {
        if (kind !== "series" || !d || !d.seasons) return ""
        var best = null, p = app.watchDoc.progress || {}, m = app.watchDoc.marks || {}
        d.seasons.forEach(function (s) { (s.episodes || []).forEach(function (e) {
            var k = "episode:" + e.id, at = Math.max((p[k] && p[k].p && p[k].p.updatedAt) || 0, (m[k] && m[k].w && m[k].at) || 0)
            if (at && (!best || at > best.at)) best = { at: at, e: e } }) })
        if (!best) return ""
        var e = best.e
        return "Where you left off: S" + e.seasonNumber + "E" + e.episodeNumber + (e.title ? " · " + e.title : "") + (e.overview ? ". " + e.overview : "")
    }
    readonly property bool owner: !!(app.health.user && app.health.user.owner) && !(api && api.profileKids)

    // ---------------------------------------------------------------- rows below Cast & crew (as in the TV app)
    property var rows: []            // [{title, items, wide, trailers}]
    property var reviewList: []
    property string rowsFor: ""
    readonly property string tmdbKind: kind === "movie" ? "movie" : "tv"
    function people() {
        var m = meta; if (!m) return []
        var lead = (m.crew || []).filter(function (c) { return c.role === "Director" || c.role === "Creator" })
        var seen = {}, out = []
        lead.concat(m.cast || []).concat(m.crew || []).forEach(function (c) { if (out.length < 30 && !seen[c.id + c.role]) { seen[c.id + c.role] = 1; out.push(c) } })
        return out
    }
    function facts() {
        var m = meta || {}, d0 = d || {}
        return [["Released", m.releaseDate || ""], ["Studio", (m.studios || []).join(", ") || d0.studio || ""], ["Network", d0.network || ""],
                ["Collection", page.collLine || m.collection || ""], ["Status", m.status || ""], ["Next episode", m.nextEpisode || ""],
                ["Ratings", (m.ratings || []).map(function (r) { return r.label + " " + r.display }).join("   ")],
                ["IMDb", m.imdbId || d0.imdbId || ""]].filter(function (f) { return f[1] !== "" })
    }
    function focusTop() {
        scroller.contentY = 0
        if (seasonsRow.visible && kind === "series") seasonsRow.forceActiveFocus()     // a series: its seasons first (↑ Rate / More)
        else if (buttons.items().length) buttons.focusFirst()
        else if (episodes.visible) episodes.forceActiveFocus()
        else if (cast.visible) cast.forceActiveFocus()
    }
    property int focusSlot: -1       // the row the remote is on (rows arrive one by one and are rebuilt)
    function rowHasFocus() { for (var i = 0; i < moreRows.count; i++) if (moreRows.itemAt(i) && moreRows.itemAt(i).activeFocus) return true; return false }
    function setRow(slot, title, items, extra) {
        var list = (items || []).filter(function (it) { return it && it.tmdbId !== page.tmdbIdNow() })
        if (!list.length) return
        var r = rows.slice()
        r.push(Object.assign({ slot: slot, title: title, items: list }, extra || {}))
        r.sort(function (a, b) { return a.slot - b.slot })
        var keep = rowHasFocus()
        rows = r
        if (keep) Qt.callLater(function () {        // back on the same row, not lost
            for (var i = 0; i < rows.length; i++) if (rows[i].slot === page.focusSlot && moreRows.itemAt(i)) { moreRows.itemAt(i).forceActiveFocus(); return }
            page.focusTop()
        })
    }
    // Safety net: if the remote's focus is ever lost on this page, the next key brings it back to the top buttons.
    Keys.onPressed: (e) => {
        var f = page.Window.activeFocusItem
        var lost = !f || f === page || f === scroller || f === scroller.contentItem || f === body
        if (lost && (e.key === Qt.Key_Up || e.key === Qt.Key_Down || e.key === Qt.Key_Left || e.key === Qt.Key_Right || Theme.isOk(e.key))) {
            page.focusTop(); e.accepted = true
        }
    }
    function tmdbIdNow() { return tmdbId || (d && d.tmdbId) || 0 }
    function loadRows() {
        var id = tmdbIdNow(), m = meta
        if (!id || !m || rowsFor === kind + id) return
        rowsFor = kind + id; rows = []; reviewList = []
        var tr = (m.trailers || []).map(function (t) { return { key: t.key, title: t.name || "Trailer", sub: (t.type || "Video") + " · YouTube", fanart: t.thumb || ("https://img.youtube.com/vi/" + t.key + "/hqdefault.jpg"), tmdbId: -1 } })
        if (tr.length) setRow(0, "Trailers & extras  ·  YouTube", tr, { wide: true, trailers: true })
        if (app.on("dver") && kind === "movie") app.get("/api/movie/" + id + "/versions", function (r) {
            page.versions = r
            var ex = (r.extras || []).map(function (e) { return { extra: e.n, title: e.title, sub: e.kind + " · on your server", fanart: page.d ? page.d.fanart : "", tmdbId: -3 - e.n } })
            if (ex.length) setRow(0.2, "Extras on your server", ex, { wide: true, trailers: true })
        }, function () {})
        app.get("/api/similar/" + tmdbKind + "/" + id, function (r) { setRow(1, "More like this", r.items) }, function () {})
        // the rest of its collection, led by the collection itself (OK = its page: Get the missing ones)
        if (kind === "movie" && m.collectionId) app.get("/api/collection/" + m.collectionId, function (c) {
            var head = { type: "collection", id: c.id, tmdbId: -2, title: "The whole collection", poster: c.poster, fanart: c.fanart,
                         caption: c.caption, badge: c.missing.length ? c.missing.length + " missing" : "✓ complete" }
            var films = (c.items || []).filter(function (x) { return x.tmdbId !== id })
            if (films.length) setRow(0.5, c.title, [head].concat(films))
            var have = (c.items || []).filter(function (x) { return x.hasFile }).length
            if (app.on("dcoll")) page.collLine = c.title + " · you have " + have + " of " + (c.items || []).length
        }, function () {})
        // the director's / creator's and the main actors' other work, merged so every name shows early
        var crewLead = (m.crew || []).filter(function (c) { return c.role === "Director" || c.role === "Creator" })[0]
        var who = (crewLead ? [crewLead] : []).concat((m.cast || []).slice(0, 3))
        var lists = [], left = who.length
        who.forEach(function (p, i) {
            app.get("/api/person/" + p.id, function (r) {
                lists[i] = r.knownFor || []
                if (p === crewLead) setRow(5, "More from " + p.name, lists[i].slice(0, 20))
                if (m.cast && m.cast[0] && p.id === m.cast[0].id) setRow(4, "More with " + p.name, lists[i].slice(0, 20))
                if (--left === 0) {
                    var seen = {}, merged = [], max = Math.max.apply(null, lists.map(function (l) { return (l || []).length }))
                    for (var k = 0; k < max; k++) lists.forEach(function (l) { var x = (l || [])[k]; if (x && !seen[x.type + x.tmdbId]) { seen[x.type + x.tmdbId] = 1; merged.push(x) } })
                    setRow(2, "More from this cast & crew", merged.slice(0, 30))
                }
            }, function () { --left })
        })
        var c = (m.companies || [])[0]
        if (c) app.get("/api/more/company/" + tmdbKind + "/" + c.id + (c.network ? "?network=true" : ""), function (r) { setRow(3, "More from " + (c.name || "this studio"), r.items) }, function () {})
        app.get("/api/reviews/" + tmdbKind + "/" + id, function (r) { page.reviewList = r.reviews || [] }, function () {})
    }
    onMetaChanged: loadRows()
    // ↑/↓ between Cast & crew (-1), the rows (0…) and Reviews (rows.length)
    function stepRows(from, dir) {
        var n = rows.length, i = from + dir
        if (i === -1 && dir > 0 && !cast.visible) i = 0
        if (i < -1) return
        if (i === -1 && dir > 0) { cast.forceActiveFocus(); return }
        if (i < 0) { if (cast.visible) cast.forceActiveFocus(); else page.focusTop(); return }
        if (i < n) { moreRows.itemAt(i).forceActiveFocus(); return }
        if (i === n && reviews.visible) { reviews.forceActiveFocus(); return }
    }

    function seasonEpisodes() {
        if (!d || !d.seasons) return []
        for (var i = 0; i < d.seasons.length; i++) if (d.seasons[i].seasonNumber === season) return d.seasons[i].episodes || []
        return []
    }

    // ---------------------------------------------------------------- Play / Download & play
    function startMovie(fromStart) {
        var p = app.progressOf("movie", tmdbId)
        app.play(target(), !fromStart && p ? Math.max(0, p.positionMs / 1000 - 5) : 0, page.extra())
    }
    function downloadAndPlay(t) {
        app.send("POST", "/api/" + t.kind + "/" + t.id + "/auto" + (t.root ? "?root=" + encodeURIComponent(t.root) : ""), null,
                 function () { waiting = t; poll.restart() },
                 function (msg) { if (msg.indexOf("already") >= 0) { waiting = t; poll.restart() } else app.toast(msg) })
    }
    function episodeMore(ep) {    // → on an episode: subtitles when it is on the server, else choose a release
        if (ep.hasFile) { app.push("SubtitlesPage.qml", { target: page.episodeTarget(ep) }); return true }
        if (ep.downloading || !app.canDownload) return false
        app.push("ReleasesPage.qml", { kind: "episode", itemId: ep.id, title: page.d ? page.d.title : "",
                 subtitle: "S" + (ep.seasonNumber < 10 ? "0" : "") + ep.seasonNumber + "E" + (ep.episodeNumber < 10 ? "0" : "") + ep.episodeNumber + (ep.title ? " · " + ep.title : "") })
        return true
    }
    function openEpisode(ep) {
        var t = episodeTarget(ep)
        if (ep.hasFile) { var p = app.progressOf("episode", ep.id); app.play(t, p ? Math.max(0, p.positionMs / 1000 - 5) : 0, page.extra(ep)); return }
        app.get("/api/episode/" + ep.id + "/status", function (st) {
            if (st.playable) app.play(t, 0, page.extra(ep))
            else if (st.state === "none") { if (app.canDownload) downloadAndPlay(t); else app.toast("This episode isn't on the server.") }
            else { waiting = t; poll.restart() }
        })
    }
    Timer {
        id: poll; interval: 2000; repeat: true; triggeredOnStart: true
        running: page.waiting !== null && page.StackView.status === StackView.Active
        onTriggered: {
            var t = page.waiting; if (!t) return
            app.get("/api/" + t.kind + "/" + t.id + "/status", function (st) {
                page.status = st
                if (st.playable && page.waiting) { page.waiting = null; app.play(t, 0) }
            }, function () {})
        }
    }

    // Any of the top buttons focused (coming back up from the rows too): the page's top, title and all, in view.
    Connections {
        target: page.Window.window
        function onActiveFocusItemChanged() {
            for (var it = page.Window.activeFocusItem; it; it = it.parent)
                if (it === buttons) { scroller.contentY = 0; return }
        }
    }

    // ---------------------------------------------------------------- look
    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.4
        source: page.d && page.d.fanart ? api.asset(page.d.fanart) : ""; sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; visible: app.look.tint !== false; color: Theme.accentDeep; opacity: 0.07 }   // the calm tint (Control → Look)
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#F8060C1C" } GradientStop { position: 0.7; color: "#B0060C1C" } GradientStop { position: 1; color: "#40060C1C" } } }

    Text { visible: page.error !== ""; anchors.centerIn: parent; text: page.error; color: Theme.softRed; font.pixelSize: 30 }

    Flickable {
        id: scroller
        anchors.fill: parent
        contentHeight: body.height + 260
        interactive: false
        Behavior on contentY { NumberAnimation { duration: 200 } }
        function toEnd() { contentY = Math.max(0, contentHeight - height) }   // the details at the bottom, all of them
        function show(item) {
            var y = item.mapToItem(body, 0, 0).y
            if (y + item.height + 80 > contentY + height) contentY = Math.min(contentHeight - height, y + item.height + 80 - height)
            if (y - 80 < contentY) contentY = Math.max(0, y - 80)
        }
        Column {
            id: body
            x: Theme.edge; y: 90; width: 1920 - 2 * Theme.edge - 400; spacing: 26   // the poster sits on the right
            Text { text: page.d ? page.d.title || "" : ""; color: Theme.textHi; font.pixelSize: 64; font.weight: Font.Bold; width: 1300; wrapMode: Text.Wrap }
            Text {
                color: Theme.gold; font.pixelSize: 28
                text: !page.d ? "" : [page.d.year || "", page.d.runtime ? page.d.runtime + " min" : "", page.d.certification || "", page.d.network || "",
                       (page.d.genres || []).slice(0, 3).join(" · "), page.d.rating ? "★ " + Number(page.d.rating).toFixed(1) : "",
                       app.on("dends") && page.kind === "movie" && page.d.runtime && page.status && page.status.playable
                           ? app.ends(page.d.runtime * 60 - (buttons.prog ? buttons.prog.positionMs / 1000 : 0)) : "",
                       page.myRate === 2 ? "♥♥" : page.myRate === 1 ? "👍" : page.myRate === 0 ? "👎" : ""].filter(function (x) { return x !== "" }).join("   ")
            }
            Text { objectName: "detailsWho"; visible: text !== ""; text: page.whoLine(); color: Theme.accent; font.pixelSize: 24; width: 1200; elide: Text.ElideRight }
            Text { visible: text !== "" && app.on("dprev"); text: page.leftOff(); color: Theme.textBody; font.pixelSize: 24; width: 1200; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight }
            Text { visible: text !== ""; text: page.versionLine(); color: Theme.muted; font.pixelSize: 24; width: 1200; elide: Text.ElideRight }
            RatingsRow { meta: page.meta }
            Text { visible: !!(page.meta && page.meta.tagline); text: page.meta ? page.meta.tagline : ""; color: Theme.muted; font.pixelSize: 28; font.italic: true }
            Text { text: page.d ? (page.d.overview || (page.meta ? page.meta.overview : "")) : ""; color: Theme.textBody; font.pixelSize: 28; wrapMode: Text.Wrap; width: 1200; maximumLineCount: 5; elide: Text.ElideRight }
            Text {
                visible: page.waiting !== null || (page.kind === "movie" && page.status && page.status.state !== "none" && !page.status.playable)
                color: Theme.accent; font.pixelSize: 28
                text: {
                    var s = page.status; if (!s) return "Starting the download…"
                    if (s.state === "searching") return "Looking for a release…"
                    if (s.state === "downloading") return "Downloading " + Theme.pct(s.progress) + (s.timeLeft ? " · " + s.timeLeft + " left" : "") + (s.streamPath ? " · buffering " + Theme.pct(s.buffered) : "") + (page.waiting ? " · it starts by itself" : "")
                    return s.message || s.state
                }
            }
            BtnRow {
                id: buttons
                focus: true
                visible: page.d !== null
                property var prog: page.kind === "movie" ? app.progressOf("movie", page.tmdbId) : null
                Btn {
                    text: buttons.prog ? "▶  Resume " + Theme.time(buttons.prog.positionMs / 1000) : "▶  Play"; primary: true
                    visible: page.kind === "movie" && page.status && page.status.playable === true
                    onClicked: page.startMovie(false)
                }
                Btn { text: "Play from start"; visible: page.kind === "movie" && !!buttons.prog && page.status && page.status.playable === true; onClicked: page.startMovie(true) }
                Btn { text: "Subtitles"; visible: page.kind === "movie" && page.status && page.status.playable === true; onClicked: app.push("SubtitlesPage.qml", { target: page.target() }) }
                Btn {
                    text: app.on("dget") ? "↓  Get it & play" : "⬇  Download & play"; primary: true
                    visible: page.kind === "movie" && app.canDownload && page.status && !page.status.playable && page.status.state === "none" && page.waiting === null
                    onClicked: page.downloadAndPlay(page.target())
                }
                Btn {
                    text: "Play when ready"; primary: true
                    visible: page.kind === "movie" && page.status && !page.status.playable && page.status.state !== "none" && page.waiting === null
                    onClicked: { page.waiting = page.target(); poll.restart() }
                }
                Btn {
                    text: "🔥 Watch & burn"
                    visible: page.kind === "movie" && app.features.burn === true && page.status && !page.status.playable && page.waiting === null
                    onClicked: app.push("ReleasesPage.qml", { kind: "movie", itemId: page.tmdbId, scope: "burn", title: page.d ? page.d.title : "", subtitle: page.d && page.d.year ? String(page.d.year) : "" })
                }
                Btn {
                    text: "Choose a release"
                    visible: page.kind === "movie" && app.canDownload && page.status && !page.status.playable && page.status.state === "none" && page.waiting === null
                    onClicked: app.push("ReleasesPage.qml", { kind: "movie", itemId: page.tmdbId, title: page.d ? page.d.title : "", subtitle: page.d && page.d.year ? String(page.d.year) : "" })
                }
                Btn { text: "Stop waiting"; visible: page.waiting !== null; onClicked: page.waiting = null }
                Btn {
                    objectName: "rateBtn"
                    text: page.myRate === 2 ? "♥♥" : page.myRate === 1 ? "👍" : page.myRate === 0 ? "👎" : "👍 Rate"
                    visible: app.on("rate") && page.d !== null && (page.kind === "movie" || page.tvdbId > 0)
                    onClicked: page.rate()
                }
                Btn {
                    text: "⋯ More"
                    visible: app.on("pdel") && page.owner && page.d !== null && ((page.kind === "movie" && !!page.d.inLibrary) || (page.kind === "series" && !!page.d.inLibrary))
                    onClicked: more.open()
                }
                Btn {
                    text: "Add to the server"; primary: true
                    visible: page.kind === "series" && page.d && !page.d.inLibrary && app.canDownload && page.tvdbId > 0
                    onClicked: app.send("POST", "/api/series/" + page.tvdbId + "/add", null, function () { app.toast("Added: the episodes appear in a moment."); page.d = null; page.load() })
                }
                Text {
                    visible: page.kind === "movie" && page.status && !page.status.playable && page.status.state === "none" && !app.canDownload
                    text: "Not on the server"; color: Theme.muted; font.pixelSize: 28; anchors.verticalCenter: parent.verticalCenter
                }
                Keys.onDownPressed: (e) => { if (seasonsRow.visible) seasonsRow.forceActiveFocus(); else page.stepRows(-2, 1); e.accepted = true }
            }

            // Seasons and episodes
            ListView {
                id: seasonsRow
                visible: page.kind === "series" && count > 0
                width: parent.width; height: 64
                orientation: ListView.Horizontal; spacing: 14
                model: page.d && page.d.seasons ? page.d.seasons : []
                delegate: Rectangle {
                    property bool on: ListView.isCurrentItem && seasonsRow.activeFocus
                    width: label.implicitWidth + 44; height: 56; radius: 28
                    color: on ? Theme.textHi : (modelData.seasonNumber === page.season ? Theme.accentDeep : Theme.navy800)
                    Text { id: label; anchors.centerIn: parent; text: modelData.seasonNumber === 0 ? "Specials" : "Season " + modelData.seasonNumber; color: parent.on ? Theme.navy950 : Theme.textHi; font.pixelSize: 26 }
                }
                onCurrentIndexChanged: if (activeFocus && model[currentIndex]) page.season = model[currentIndex].seasonNumber
                onActiveFocusChanged: if (activeFocus) { if (buttons.items().length) scroller.show(seasonsRow); else scroller.contentY = 0; for (var i = 0; i < model.length; i++) if (model[i].seasonNumber === page.season) currentIndex = i }
                Keys.onUpPressed: { if (buttons.items().length) buttons.focusFirst(); else scroller.contentY = 0 }
                Keys.onDownPressed: page.stepRows(-2, 1)
                Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.push("EpisodesPage.qml", { host: page, focusId: page.openAtEpisode }); e.accepted = true } }
            }
            Text { visible: seasonsRow.visible; color: seasonsRow.activeFocus ? Theme.accent : Theme.muted; font.pixelSize: 24
                   text: "OK: the episodes of " + (page.season === 0 ? "Specials" : "Season " + page.season) + "  ·  ↓ Cast & crew and more" }
            ListView {
                id: episodes
                visible: false                         // the episodes have their own page now (OK on a season)
                width: parent.width; height: Math.min(count, 4) * 128
                clip: true; spacing: 8
                model: page.seasonEpisodes()
                highlightMoveDuration: 150
                delegate: Rectangle {
                    property bool on: ListView.isCurrentItem && episodes.activeFocus
                    property var prog: app.progressOf("episode", modelData.id)
                    width: episodes.width; height: 120; radius: 14
                    color: on ? Theme.navy700 : Theme.navy850
                    border.width: on ? 3 : 0; border.color: Theme.textHi
                    Image {
                        id: still; x: 10; y: 10; width: 178; height: 100; fillMode: Image.PreserveAspectCrop; asynchronous: true
                        source: modelData.still ? api.asset(modelData.still) : ""; sourceSize.width: 360
                    }
                    Column {
                        anchors { left: still.right; leftMargin: 22; right: parent.right; rightMargin: 24; verticalCenter: parent.verticalCenter }
                        spacing: 6
                        Text {
                            width: parent.width; elide: Text.ElideRight; font.pixelSize: 28; color: Theme.textHi
                            text: modelData.episodeNumber + ". " + (modelData.title || "Episode " + modelData.episodeNumber) + (app.watched("episode", modelData.id) ? "   ✓" : "")
                        }
                        Text {
                            width: parent.width; elide: Text.ElideRight; font.pixelSize: 22
                            color: modelData.hasFile ? Theme.accent : Theme.muted
                            text: (modelData.hasFile ? (parent.parent.prog ? "Resume " + Theme.time(parent.parent.prog.positionMs / 1000) : "On the server") + "  ·  →: subtitles" : (modelData.downloading ? "Downloading" : (app.canDownload ? "OK: download & play  ·  →: choose a release" : "Not on the server")))
                                  + (modelData.airDate ? "   ·   " + modelData.airDate : "")
                        }
                    }
                }
                Keys.onPressed: (e) => {
                    if (Theme.isOk(e.key) && currentIndex >= 0) { page.openEpisode(model[currentIndex]); e.accepted = true }
                    // → (or Menu where the TV passes it on; Samsung keeps Menu for its e-Manual): more for this episode
                    else if ((Theme.isMenu(e.key) || e.key === Qt.Key_Right) && currentIndex >= 0) { e.accepted = page.episodeMore(model[currentIndex]) }
                }
                Keys.onUpPressed: (e) => { if (currentIndex > 0) currentIndex--; else seasonsRow.forceActiveFocus() }
                Keys.onDownPressed: (e) => { if (currentIndex < count - 1) currentIndex++; else page.stepRows(-2, 1) }
                onActiveFocusChanged: if (activeFocus) scroller.show(episodes)
            }

            Text { visible: cast.visible; text: "Cast & crew"; color: cast.activeFocus ? Theme.textHi : Theme.textBody; font.pixelSize: 32; font.weight: Font.DemiBold }
            ListView {
                id: cast
                visible: count > 0
                width: 1920 - 2 * Theme.edge; height: 420
                orientation: ListView.Horizontal; spacing: 30
                model: page.people()
                highlightMoveDuration: 150
                preferredHighlightBegin: 0; preferredHighlightEnd: width - 260; highlightRangeMode: ListView.ApplyRange
                delegate: Column {
                    property bool on: ListView.isCurrentItem && cast.activeFocus
                    width: 220; spacing: 10
                    Rectangle {
                        width: 220; height: 300; radius: 16; color: Theme.navy800; clip: true
                        border.width: parent.on ? 5 : 0; border.color: Theme.textHi
                        scale: parent.on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: 120 } }
                        Text { anchors.centerIn: parent; text: (modelData.name || "?").split(" ").map(function (w) { return w.charAt(0) }).slice(0, 2).join(""); color: Theme.muted; font.pixelSize: 72 }
                        Image { anchors.fill: parent; anchors.margins: parent.border.width; fillMode: Image.PreserveAspectCrop; asynchronous: true; source: modelData.photo ? api.asset(modelData.photo) : ""; sourceSize.width: 260 }
                    }
                    Text { width: 220; text: modelData.name || ""; color: parent.on ? Theme.textHi : Theme.textBody; font.pixelSize: 26; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Text { width: 220; text: modelData.role || ""; color: Theme.muted; font.pixelSize: 22; elide: Text.ElideRight }
                }
                Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.push("PersonPage.qml", { personId: model[currentIndex].id }); e.accepted = true } }
                Keys.onUpPressed: { if (episodes.visible) episodes.forceActiveFocus(); else if (seasonsRow.visible) seasonsRow.forceActiveFocus(); else page.focusTop() }
                Keys.onDownPressed: page.stepRows(-1, 1)
                onActiveFocusChanged: if (activeFocus) { if (page.rows.length === 0 && !reviews.visible) scroller.toEnd(); else scroller.show(cast) }
            }
            // Trailers & extras, More like this, More from this cast & crew, the studio, the lead actor, the director
            Repeater {
                id: moreRows
                model: page.rows
                delegate: MediaRow {
                    id: mr
                    width: 1920 - Theme.edge
                    x: -Theme.edge
                    title: modelData.title; items: modelData.items; wide: !!modelData.wide
                    captionOf: modelData.trailers ? function (it) { return it.sub } : function (it) { return [it.year || "", it.role || ""].filter(function (x) { return x !== "" }).join(" · ") }
                    onActivated: (item) => {
                        if (item.extra !== undefined) player.playTrailer(api.relay("/stream/extra/" + page.tmdbId + "/" + item.extra), item.title, api.setting("hwdec") === "on" ? "auto-safe" : "no")
                        else if (modelData.trailers) app.push("TrailerPage.qml", { youtubeKey: item.key, title: item.title })
                        else app.openItem(item)
                    }
                    Keys.onUpPressed: page.stepRows(index, -1)
                    Keys.onDownPressed: page.stepRows(index, 1)
                    onActiveFocusChanged: if (activeFocus) { page.focusSlot = modelData.slot; if (index === page.rows.length - 1 && !reviews.visible) scroller.toEnd(); else scroller.show(mr) }
                }
            }
            // Reviews (TMDB) and the details
            Text { visible: reviews.visible; text: "Reviews"; color: reviews.activeFocus ? Theme.textHi : Theme.textBody; font.pixelSize: 32; font.weight: Font.DemiBold }
            ListView {
                id: reviews
                visible: count > 0
                width: 1920 - 2 * Theme.edge; height: 250
                orientation: ListView.Horizontal; spacing: 24
                model: page.reviewList
                highlightMoveDuration: 150
                delegate: Rectangle {
                    property bool on: ListView.isCurrentItem && reviews.activeFocus
                    width: 640; height: 230; radius: 16; color: on ? Theme.navy700 : Theme.navy850
                    border.width: on ? 4 : 0; border.color: Theme.textHi
                    Column {
                        x: 24; y: 18; width: parent.width - 48; spacing: 8
                        Text { width: parent.width; elide: Text.ElideRight; color: Theme.textHi; font.pixelSize: 26; font.weight: Font.DemiBold
                               text: modelData.author + (modelData.rating ? "   ★ " + Math.round(modelData.rating) + "/10" : "") }
                        Text { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight; color: Theme.textBody; font.pixelSize: 22
                               text: modelData.content }
                    }
                }
                Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.push("ReviewPage.qml", { review: model[currentIndex], title: page.d ? page.d.title : "" }); e.accepted = true } }
                Keys.onUpPressed: page.stepRows(page.rows.length, -1)
                Keys.onDownPressed: scroller.toEnd()
                onActiveFocusChanged: if (activeFocus) scroller.toEnd()
            }
            Column {
                id: detailsPanel
                visible: page.facts().length > 0
                spacing: 8
                Text { text: "Details"; color: Theme.textBody; font.pixelSize: 32; font.weight: Font.DemiBold }
                Repeater {
                    id: factRows
                    model: page.facts()
                    Row {
                        spacing: 20
                        Text { width: 240; text: modelData[0]; color: Theme.muted; font.pixelSize: 24 }
                        Text { width: 1200; text: modelData[1]; color: Theme.textBody; font.pixelSize: 24; wrapMode: Text.Wrap }
                    }
                }
                Item { objectName: "detailsEnd"; width: 1; height: 1 }      // the last line's end (tests)
            }
        }
    }
    Image {
        visible: page.d !== null && !!page.d.poster
        x: 1920 - Theme.edge - 360; y: 110; width: 360; height: 540; fillMode: Image.PreserveAspectCrop; asynchronous: true
        source: page.d && page.d.poster ? api.asset(page.d.poster) : ""; sourceSize.width: 400
        opacity: scroller.contentY < 100 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }

    // ⋯ More (owner only): Delete from the server. It goes to Radarr's / Sonarr's Recycle bin, so it can come back.
    FocusScope {
        id: more
        objectName: "detailsMore"
        visible: false; z: 20
        anchors.centerIn: parent; width: 900; height: mcol.height + 80
        property bool sure: false
        function open() { sure = false; visible = true; mFirst.forceActiveFocus() }
        function close() { visible = false; page.focusTop() }
        Rectangle { anchors.fill: parent; radius: 24; color: Theme.navy800; border.color: Theme.navy600 }
        Column {
            id: mcol; anchors.centerIn: parent; spacing: 18; width: 780
            Text { text: page.d ? page.d.title || "" : ""; color: Theme.textHi; font.pixelSize: 32; font.weight: Font.DemiBold; width: parent.width; elide: Text.ElideRight }
            Text { width: parent.width; wrapMode: Text.Wrap; color: more.sure ? Theme.softRed : Theme.textBody; font.pixelSize: 24
                   text: more.sure ? "Sure? The files go to the Recycle bin of " + (page.kind === "movie" ? "Radarr" : "Sonarr") + " (you can bring them back from there) and the title leaves the library."
                                   : "Owner only. Only works when the Recycle bin is turned on in " + (page.kind === "movie" ? "Radarr" : "Sonarr") + "." }
            Btn { id: mFirst; width: parent.width; text: more.sure ? "Yes, delete it" : "🗑  Delete from the server"; KeyNavigation.down: mBack
                  onClicked: {
                      if (!more.sure) { more.sure = true; return }
                      var path = page.kind === "movie" ? "/api/movie/" + page.tmdbId + "/delete" : "/api/series/" + page.tvdbId + "/delete"
                      app.send("POST", path, { confirm: true }, function () { more.close(); app.toast("Deleted: " + (page.d ? page.d.title : "") + " (in the Recycle bin)"); app.back() },
                               function (m) { more.close(); app.toast(m) })
                  } }
            Btn { id: mBack; width: parent.width; text: "Cancel"; KeyNavigation.up: mFirst; onClicked: more.close() }
        }
        Keys.onPressed: (e) => { if (Theme.isBack(e.key)) { more.close(); e.accepted = true } }
    }
}
