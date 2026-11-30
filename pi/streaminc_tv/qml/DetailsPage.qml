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
                buttons.focusFirst()
                if (tmdbId) app.get("/api/meta/tv/" + tmdbId, function (m) { meta = m }, function () {})
            }, function (msg) { error = msg })
        }
    }
    Component.onCompleted: load()
    StackView.onActivated: { app.refreshWatch(); if (d && kind === "movie") app.get("/api/movie/" + tmdbId, function (m) { d = m; status = m.status }, function () {}) }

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

    // ---------------------------------------------------------------- look
    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.4
        source: page.d && page.d.fanart ? api.asset(page.d.fanart) : ""; sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#F8060C1C" } GradientStop { position: 0.7; color: "#B0060C1C" } GradientStop { position: 1; color: "#40060C1C" } } }

    Text { visible: page.error !== ""; anchors.centerIn: parent; text: page.error; color: Theme.softRed; font.pixelSize: 30 }

    Flickable {
        id: scroller
        anchors.fill: parent
        contentHeight: body.height + 120
        interactive: false
        Behavior on contentY { NumberAnimation { duration: 200 } }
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
                       (page.d.genres || []).slice(0, 3).join(" · "), page.d.rating ? "★ " + Number(page.d.rating).toFixed(1) : ""].filter(function (x) { return x !== "" }).join("   ")
            }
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
                    text: "⬇  Download & play"; primary: true
                    visible: page.kind === "movie" && app.canDownload && page.status && !page.status.playable && page.status.state === "none" && page.waiting === null
                    onClicked: page.downloadAndPlay(page.target())
                }
                Btn {
                    text: "Play when ready"; primary: true
                    visible: page.kind === "movie" && page.status && !page.status.playable && page.status.state !== "none" && page.waiting === null
                    onClicked: { page.waiting = page.target(); poll.restart() }
                }
                Btn {
                    text: "Choose a release"
                    visible: page.kind === "movie" && app.canDownload && page.status && !page.status.playable && page.status.state === "none" && page.waiting === null
                    onClicked: app.push("ReleasesPage.qml", { kind: "movie", itemId: page.tmdbId, title: page.d ? page.d.title : "", subtitle: page.d && page.d.year ? String(page.d.year) : "" })
                }
                Btn { text: "Stop waiting"; visible: page.waiting !== null; onClicked: page.waiting = null }
                Btn {
                    text: "Add to the server"; primary: true
                    visible: page.kind === "series" && page.d && !page.d.inLibrary && app.canDownload && page.tvdbId > 0
                    onClicked: app.send("POST", "/api/series/" + page.tvdbId + "/add", null, function () { app.toast("Added: the episodes appear in a moment."); page.d = null; page.load() })
                }
                Text {
                    visible: page.kind === "movie" && page.status && !page.status.playable && page.status.state === "none" && !app.canDownload
                    text: "Not on the server"; color: Theme.muted; font.pixelSize: 28; anchors.verticalCenter: parent.verticalCenter
                }
                Keys.onDownPressed: (e) => { if (seasonsRow.visible) seasonsRow.forceActiveFocus(); else if (cast.visible) cast.forceActiveFocus(); e.accepted = true }
                onActiveFocusChanged: if (activeFocus) scroller.contentY = 0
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
                onActiveFocusChanged: if (activeFocus) { scroller.show(seasonsRow); for (var i = 0; i < model.length; i++) if (model[i].seasonNumber === page.season) currentIndex = i }
                Keys.onUpPressed: buttons.focusFirst()
                Keys.onDownPressed: if (episodes.count) episodes.forceActiveFocus(); else if (cast.visible) cast.forceActiveFocus()
            }
            ListView {
                id: episodes
                visible: page.kind === "series" && count > 0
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
                Keys.onDownPressed: (e) => { if (currentIndex < count - 1) currentIndex++; else if (cast.visible) cast.forceActiveFocus() }
                onActiveFocusChanged: if (activeFocus) scroller.show(episodes)
            }

            Text { visible: cast.visible; text: "Cast & crew"; color: Theme.textBody; font.pixelSize: 32; font.weight: Font.DemiBold }
            ListView {
                id: cast
                visible: count > 0
                width: parent.width; height: 300
                orientation: ListView.Horizontal; spacing: 24
                model: page.meta ? (page.meta.cast || []).slice(0, 20).concat((page.meta.crew || []).slice(0, 6)) : []
                delegate: Column {
                    property bool on: ListView.isCurrentItem && cast.activeFocus
                    width: 170; spacing: 8
                    Rectangle {
                        width: 170; height: 200; radius: 14; color: Theme.navy800; clip: true
                        border.width: parent.on ? 4 : 0; border.color: Theme.textHi
                        Text { anchors.centerIn: parent; text: (modelData.name || "?").charAt(0); color: Theme.muted; font.pixelSize: 64 }
                        Image { anchors.fill: parent; anchors.margins: parent.border.width; fillMode: Image.PreserveAspectCrop; asynchronous: true; source: modelData.photo ? api.asset(modelData.photo) : ""; sourceSize.width: 200 }
                    }
                    Text { width: 170; text: modelData.name || ""; color: parent.on ? Theme.textHi : Theme.textBody; font.pixelSize: 22; elide: Text.ElideRight }
                    Text { width: 170; text: modelData.role || ""; color: Theme.muted; font.pixelSize: 19; elide: Text.ElideRight }
                }
                Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.push("PersonPage.qml", { personId: model[currentIndex].id }); e.accepted = true } }
                Keys.onUpPressed: { if (episodes.visible) episodes.forceActiveFocus(); else if (seasonsRow.visible) seasonsRow.forceActiveFocus(); else buttons.focusFirst() }
                onActiveFocusChanged: if (activeFocus) scroller.show(cast)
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
}
