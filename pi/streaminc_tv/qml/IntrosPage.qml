import QtQuick

// Settings → Intros, credits & next episode: how this box skips intros and recaps, Up next at the credits, and what
// the bridge has found so far (it listens to every season and movie in the background).
FocusScope {
    id: page
    readonly property var modes: ["auto", "button", "off"]
    readonly property var modeNames: ({ auto: "skipped by themselves", button: "a Skip button (OK to skip)", off: "always played" })
    property string mode: api.setting("introSkip") || "auto"
    property bool autoNext: api.setting("autoNext") !== "0"
    property var status: null
    function refresh() { app.get("/api/detect/status", function (r) { page.status = r }, function () {}) }
    Component.onCompleted: { refresh(); col.focusFirst() }
    Timer { interval: 5000; repeat: true; running: true; onTriggered: page.refresh() }

    function statusText(s) {
        if (!s) return "Asking the bridge…"
        if (!s.available) return "The bridge has no ffmpeg, so it can't listen for intros. Install ffmpeg on the bridge (the Docker image has it)."
        if (!s.enabled) return "Automatic detection is off on the bridge (bridge setup → Automatic intro detection). Chapters in the files and your own markers still work."
        var t = (s.known || 0) + " files known" + (s.current ? "  ·  working on " + (s.current[0] === "movie" ? "a movie" : "series " + s.current[1] + ", season " + s.current[2]) : "")
            + (s.queued ? "  ·  " + s.queued + " waiting" : "") + "  ·  " + (s.method === "chromaprint" ? "Chromaprint" : "built-in fingerprint")
        return t
    }

    Column {
        id: col
        x: Theme.edge; y: 140; spacing: 24
        function items() { var o = []; for (var i = 0; i < children.length; i++) if (children[i].visible && children[i].hasOwnProperty("clicked")) o.push(children[i]); return o }
        function focusFirst() { var it = items(); if (it.length) it[0].forceActiveFocus() }
        function move(d) { var it = items(); for (var i = 0; i < it.length; i++) if (it[i].activeFocus) { if (i + d >= 0 && i + d < it.length) { it[i + d].forceActiveFocus(); return true } else return false } return false }
        Keys.onDownPressed: (e) => { e.accepted = move(1) }
        Keys.onUpPressed: (e) => { e.accepted = move(-1) }

        Text { text: "Intros, credits & next episode"; color: Theme.textHi; font.pixelSize: 52; font.weight: Font.Bold }
        Btn {
            text: "Intros and recaps: " + page.modeNames[page.mode]
            onClicked: { page.mode = page.modes[(page.modes.indexOf(page.mode) + 1) % page.modes.length]; api.setSetting("introSkip", page.mode) }
        }
        Btn {
            text: "Next episode at the credits: " + (page.autoNext ? "after a 10-second countdown" : "only at the very end")
            onClicked: { page.autoNext = !page.autoNext; api.setSetting("autoNext", page.autoNext ? "" : "0") }
        }
        Btn {
            text: "Find intros & credits for the whole library now"
            onClicked: app.send("POST", "/api/detect/library", null,
                                function (r) { app.toast((r && r.queued) + " seasons and movies queued: what you watch still goes first"); page.refresh() },
                                function (m) { app.toast(m) })
        }
        Text { width: 1600; wrapMode: Text.Wrap; color: Theme.textBody; font.pixelSize: 26; text: "On the bridge: " + page.statusText(page.status) }
        Text { visible: !!(page.status && page.status.problem); width: 1600; wrapMode: Text.Wrap; color: Theme.gold; font.pixelSize: 26
               text: page.status && page.status.problem ? "⚠ " + page.status.problem : "" }
        Text { width: 1600; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 24
               text: "The bridge listens to every season in the background: episodes share the same opening theme and the same end music, so it finds where they are in each file (a season with one episode is compared with the seasons next to it; a movie's credits are its long dark ending). New episodes are done within a few hours, the rest of the library twice a day, and whatever you start watching goes first. Chapters in the file and markers you set in the TV app still win." }
    }
}
