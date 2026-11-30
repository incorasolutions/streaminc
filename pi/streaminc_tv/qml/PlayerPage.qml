import QtQuick

// Playing a movie or an episode (mpv). OK: pause / play · ←/→: 10 s (hold: faster) · ↑ or Menu: audio & subtitles ·
// Back: stop (where you stopped is saved, for every device).
FocusScope {
    id: page
    property var target: ({})
    property real start: 0
    property bool osd: true
    property bool panel: false
    property bool audioChosen: false
    property var subResults: null
    property string subMessage: ""
    property var next: null
    property int countdown: 0
    property bool finished: false

    readonly property string preferredAudio: api.setting("audioLanguage") || (app.features.audioLanguage || "")
    function streamPath() { return "/stream/" + target.kind + "/" + target.id }
    function save() { if (video.duration > 0) api.saveProgress(JSON.stringify(target), video.position, video.duration) }
    function showOsd() { osd = true; osdTimer.restart() }
    function leave() { save(); video.stop(); app.back() }

    Component.onCompleted: {
        api.setSetting("playing", "1")          // cleared when playback ends normally (see app.py)
        video.visible = true
        video.setAspect("fit")
        video.play(api.relay(streamPath()), start)
        // The subtitle used last time for this title (kept on the bridge).
        app.get("/api/subtitles/saved/" + target.kind + "/" + target.id, function (r) {
            var s = r && r.saved
            if (s && !s.off && s.id) video.addSubtitle(api.relay("/api/subtitles/file/" + encodeURIComponent(s.id) + (s.offset ? "?offset=" + s.offset : "")), s.label || s.langName || "Subtitle", s.lang || "")
        }, function () {})
    }
    Component.onDestruction: { video.stop(); video.visible = false; api.setSetting("playing", "") }

    readonly property var video: app.video
    Connections {
        target: page.video
        function onTracksChanged() {
            if (page.audioChosen || !page.preferredAudio) return
            var t = JSON.parse(page.video.tracks), audio = t.filter(function (x) { return x.type === "audio" })
            if (audio.length === 0) return
            page.audioChosen = true
            for (var i = 0; i < audio.length; i++)
                if (api.sameLanguage(audio[i].lang, page.preferredAudio) || api.sameLanguage(audio[i].title, page.preferredAudio)) {
                    if (!audio[i].selected) page.video.setAudio(audio[i].id)
                    return
                }
        }
        function onEnded(reason) {
            if (reason === "eof") { page.finished = true; api.saveProgress(JSON.stringify(page.target), page.video.duration, page.video.duration); page.upNext() }
            else if (reason === "error") { app.toast("This file can't be played right now."); app.back() }
        }
    }
    Timer { interval: 15000; repeat: true; running: video.duration > 0 && !video.paused; onTriggered: page.save() }
    Timer { id: osdTimer; interval: 4000; onTriggered: if (!video.paused && !page.panel) page.osd = false }

    // ---------------------------------------------------------------- next episode
    function upNext() {
        if (target.kind !== "episode") { app.back(); return }
        app.get("/api/episode/" + target.id + "/next", function (r) {
            var n = r && r.next
            if (!n || !n.hasFile) { app.back(); return }
            next = n; countdown = 10; nextTimer.restart(); nextBtns.focusFirst()
        }, function () { app.back() })
    }
    function playNext() {
        var n = next; next = null; nextTimer.stop()
        var t = { kind: "episode", id: n.id, title: (n.seriesTitle ? n.seriesTitle + " · " : "") + "S" + n.seasonNumber + "E" + n.episodeNumber + (n.title ? " · " + n.title : ""),
                  poster: target.poster, parentTvdbId: n.tvdbId || target.parentTvdbId }
        target = t; finished = false; audioChosen = false
        video.play(api.relay(streamPath()), 0)
        keys.forceActiveFocus()
    }
    Timer { id: nextTimer; interval: 1000; repeat: true; onTriggered: { if (--page.countdown <= 0) page.playNext() } }

    // ---------------------------------------------------------------- remote
    Item { id: keys; focus: true }      // holds the focus while no menu is open; the keys come to the page below
    Keys.onPressed: (e) => {
        if (page.panel || page.next) return
        var k = e.key
        if (Theme.isBack(k) || k === Qt.Key_MediaStop) { page.leave() }
        else if (Theme.isOk(k) || k === Qt.Key_MediaTogglePlayPause || k === Qt.Key_MediaPlay || k === Qt.Key_MediaPause || k === Qt.Key_P) {
            if (!(k === Qt.Key_MediaPlay && !video.paused) && !(k === Qt.Key_MediaPause && video.paused)) video.togglePause()
            page.showOsd()
        }
        else if (k === Qt.Key_Left || k === Qt.Key_AudioRewind) { video.seek(e.isAutoRepeat ? -30 : -10); page.showOsd() }
        else if (k === Qt.Key_Right || k === Qt.Key_AudioForward) { video.seek(e.isAutoRepeat ? 30 : 10); page.showOsd() }
        else if (k === Qt.Key_PageUp || k === Qt.Key_MediaNext) { video.seek(600); page.showOsd() }
        else if (k === Qt.Key_PageDown || k === Qt.Key_MediaPrevious) { video.seek(-600); page.showOsd() }
        else if (k === Qt.Key_Up || Theme.isMenu(k)) { page.openPanel() }
        else if (k === Qt.Key_Down) { page.showOsd() }
        else return
        e.accepted = true
    }

    // ---------------------------------------------------------------- on-screen info
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 260
        opacity: page.osd || video.paused ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        gradient: Gradient { GradientStop { position: 0; color: "#00000000" } GradientStop { position: 1; color: "#E0000000" } }
        Text { x: Theme.edge; y: 70; text: page.target.title || ""; color: Theme.textHi; font.pixelSize: 38; font.weight: Font.DemiBold; width: 1500; elide: Text.ElideRight }
        Rectangle {
            x: Theme.edge; y: 150; width: 1920 - 2 * Theme.edge; height: 10; radius: 5; color: "#40FFFFFF"
            Rectangle { width: video.duration > 0 ? parent.width * video.position / video.duration : 0; height: parent.height; radius: 5; color: Theme.accent }
        }
        Text { x: Theme.edge; y: 180; text: Theme.time(video.position) + (video.paused ? "   ❚❚ paused" : "") + (video.buffering ? "   buffering…" : ""); color: Theme.textBody; font.pixelSize: 28 }
        Text { anchors { right: parent.right; rightMargin: Theme.edge } y: 180; text: "−" + Theme.time(video.duration - video.position) + "   ·   ↑ audio & subtitles"; color: Theme.muted; font.pixelSize: 28 }
    }
    Text { visible: video.duration <= 0; anchors.centerIn: parent; text: "Starting…"; color: Theme.muted; font.pixelSize: 34 }

    // ---------------------------------------------------------------- audio & subtitles
    function openPanel() {
        panel = true; osd = true
        tracksModel.reload()
        audioList.forceActiveFocus()
    }
    function closePanel() { panel = false; keys.forceActiveFocus(); showOsd() }
    function findSubtitles() {
        subMessage = "Looking for subtitles…"; subResults = null
        var langs = [api.setting("subtitleLanguages") || "en"]
        if (preferredAudio) langs.push(preferredAudio)
        app.get("/api/subtitles/" + target.kind + "/" + target.id + "?langs=" + encodeURIComponent(langs.join(",")), function (r) {
            subResults = r.subtitles || []; subMessage = r.message || (subResults.length ? "" : "No subtitles found."); subList.forceActiveFocus()
        }, function (m) { subMessage = m })
    }
    function useSubtitle(s) {
        video.addSubtitle(api.relay("/api/subtitles/file/" + encodeURIComponent(s.id)), s.label || s.langName, s.lang)
        app.send("PUT", "/api/subtitles/saved/" + target.kind + "/" + target.id, { id: s.id, lang: s.lang, langName: s.langName, provider: s.provider, label: s.label, offset: 0, off: false }, function () {}, function () {})
        subResults = null; closePanel()
    }
    QtObject {
        id: tracksModel
        property var audio: []
        property var subs: []
        function reload() {
            var t = JSON.parse(video.tracks)
            audio = t.filter(function (x) { return x.type === "audio" })
            subs = [{ id: 0, title: "Off", lang: "", selected: t.filter(function (x) { return x.type === "sub" && x.selected }).length === 0 }]
                .concat(t.filter(function (x) { return x.type === "sub" })).concat([{ id: -1, title: "Find subtitles…", lang: "" }])
        }
    }
    function trackName(t) {
        if (t.id === 0 || t.id === -1) return t.title
        return [t.title, t.lang ? t.lang.toUpperCase() : "", t.codec ? t.codec.toUpperCase() : "", t.channels ? t.channels + " ch" : ""].filter(function (x) { return x }).join(" · ") || ("Track " + t.id)
    }
    Rectangle {
        visible: page.panel
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 1100; color: "#F00A1530"
        Row {
            x: 50; y: 70; spacing: 50
            Column {
                spacing: 14
                Text { text: "Audio"; color: Theme.muted; font.pixelSize: 28 }
                ListView {
                    id: audioList; width: 470; height: 800; spacing: 8; clip: true
                    model: tracksModel.audio
                    delegate: Rectangle {
                        property bool on: ListView.isCurrentItem && audioList.activeFocus
                        width: 470; height: 72; radius: 12; color: on ? Theme.textHi : (modelData.selected ? Theme.navy600 : "transparent")
                        Text { x: 20; anchors.verticalCenter: parent.verticalCenter; width: 430; elide: Text.ElideRight; text: (modelData.selected ? "✓  " : "") + page.trackName(modelData); color: parent.on ? Theme.navy950 : Theme.textHi; font.pixelSize: 26 }
                    }
                    Keys.onPressed: (e) => {
                        if (Theme.isOk(e.key)) { video.setAudio(model[currentIndex].id); page.closePanel() }
                        else if (Theme.isBack(e.key)) page.closePanel()
                        else if (e.key === Qt.Key_Right) subList.forceActiveFocus()
                        else return
                        e.accepted = true
                    }
                }
            }
            Column {
                spacing: 14
                Text { text: page.subResults ? "Subtitles to download" : "Subtitles"; color: Theme.muted; font.pixelSize: 28 }
                Text { visible: page.subMessage !== ""; text: page.subMessage; color: Theme.gold; font.pixelSize: 24; width: 470; wrapMode: Text.Wrap }
                ListView {
                    id: subList; width: 470; height: 760; spacing: 8; clip: true
                    model: page.subResults ? page.subResults : tracksModel.subs
                    delegate: Rectangle {
                        property bool on: ListView.isCurrentItem && subList.activeFocus
                        width: 470; height: 72; radius: 12; color: on ? Theme.textHi : (modelData.selected ? Theme.navy600 : "transparent")
                        Text {
                            x: 20; anchors.verticalCenter: parent.verticalCenter; width: 430; elide: Text.ElideRight; font.pixelSize: 24; color: parent.on ? Theme.navy950 : Theme.textHi
                            text: page.subResults ? ((modelData.langName || modelData.lang) + " · " + (modelData.label || modelData.provider)) : (modelData.selected ? "✓  " : "") + page.trackName(modelData)
                        }
                    }
                    Keys.onPressed: (e) => {
                        if (Theme.isOk(e.key)) {
                            var it = model[currentIndex]
                            if (page.subResults) page.useSubtitle(it)
                            else if (it.id === -1) page.findSubtitles()
                            else {
                                video.setSubtitle(it.id); page.closePanel()
                                if (it.id === 0) app.send("PUT", "/api/subtitles/saved/" + page.target.kind + "/" + page.target.id, { off: true }, function () {}, function () {})
                            }
                        }
                        else if (Theme.isBack(e.key)) { if (page.subResults) { page.subResults = null; page.subMessage = "" } else page.closePanel() }
                        else if (e.key === Qt.Key_Left) audioList.forceActiveFocus()
                        else return
                        e.accepted = true
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------------- Up next
    Rectangle {
        visible: page.next !== null
        anchors.fill: parent; color: "#E0060C1C"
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
