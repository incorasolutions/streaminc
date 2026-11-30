import QtQuick
import QtQuick.Controls

// Playing a movie or an episode: mpv runs full screen on top (its own program); the remote goes to it.
// This screen shows behind it, saves where you are for every device, and offers the next episode at the end.
FocusScope {
    id: page
    property var target: ({})
    property real start: 0
    property var next: null
    property int countdown: 0
    property string status: "Starting…"
    property bool forSubtitles: false     // mpv was stopped to choose a subtitle; play on from `resumeAt` after
    property real resumeAt: 0

    readonly property string preferredAudio: api.setting("audioLanguage") || (app.features.audioLanguage || "")
    function streamPath() { return "/stream/" + target.kind + "/" + target.id }

    function begin(from) {
        status = "Starting…"
        // The subtitle used last time for this title (kept on the bridge) comes along.
        app.get("/api/subtitles/saved/" + target.kind + "/" + target.id, function (r) { launch(from, r && r.saved) },
                function () { launch(from, null) })
    }
    function launch(from, saved) {
        var subs = []
        if (saved && !saved.off && saved.id)
            subs.push([api.relay("/api/subtitles/file/" + encodeURIComponent(saved.id) + (saved.offset ? "?offset=" + saved.offset : "")),
                       saved.label || saved.langName || "Subtitle", saved.lang || ""])
        api.setSetting("playing", "1")
        player.playFile(api.relay(streamPath()), from, target.title || "", api.mpvLanguages(preferredAudio), JSON.stringify(subs),
                        api.setting("hwdec") === "on" ? "auto-safe" : "no")
        status = "Playing " + (target.title || "")
    }
    function save() { if (player.duration > 0) api.saveProgress(JSON.stringify(target), player.position, player.duration) }

    Component.onCompleted: begin(start)
    Component.onDestruction: { if (player.running) player.stop() }
    Timer { interval: 15000; repeat: true; running: player.running; onTriggered: page.save() }

    // Menu in the player: streaminc's subtitle search. mpv stops at your place, the list opens, and playback goes on.
    StackView.onActivated: if (forSubtitles) { forSubtitles = false; begin(resumeAt) }
    Connections {
        target: player
        function onAsked(what) {
            if (what === "subtitles" && player.running) { page.forSubtitles = true; page.resumeAt = Math.max(0, player.position - 2); player.stop() }
        }
        function onFinished(reason, position, duration) {
            api.setSetting("playing", "")
            if (page.forSubtitles) {
                if (duration > 0) api.saveProgress(JSON.stringify(page.target), position, duration)
                app.push("SubtitlesPage.qml", { target: page.target })
                return
            }
            if (duration > 0) api.saveProgress(JSON.stringify(page.target), reason === "eof" ? duration : position, duration)
            if (reason === "eof") page.upNext()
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
