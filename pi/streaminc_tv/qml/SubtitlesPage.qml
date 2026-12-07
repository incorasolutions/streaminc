import QtQuick

// Subtitles for a movie or an episode: found through the bridge (OpenSubtitles, Subs.ro…), downloaded once and
// remembered on the bridge for every device. The player then shows it (↓ in the player switches subtitles).
FocusScope {
    id: page
    property var target: ({})
    property var results: null
    property var saved: null
    property string message: "Looking for subtitles…"
    readonly property string langs: [api.setting("subtitleLanguages") || "ro,en"].concat(api.setting("audioLanguage") || app.features.audioLanguage || []).join(",")
    Component.onCompleted: {
        app.get("/api/subtitles/saved/" + target.kind + "/" + target.id, function (r) { page.saved = r && r.saved }, function () {})
        app.get("/api/subtitles/" + target.kind + "/" + target.id + "?langs=" + encodeURIComponent(langs), function (r) {
            page.results = page.grouped(r.subtitles || [])
            page.message = r.message || ((r.subtitles || []).length ? "" : "No subtitles found for " + page.langs + ".")
            list.forceActiveFocus()
        }, function (m) { page.message = m; page.results = [{ id: "", off: true, langName: "No subtitles", label: "" }]; list.forceActiveFocus() })
    }
    // The bridge's list comes by language (yours first), grouped by service: a header row starts each group
    // (Română · Subs.ro, Română · Titrari.ro…); headers are skipped by ↑/↓.
    function grouped(list) {
        var out = [{ id: "", off: true, langName: "No subtitles", label: "" }], last = ""
        for (var i = 0; i < list.length; i++) {
            var g = list[i].group || ((list[i].langName || list[i].lang) + " · " + list[i].provider)
            if (g !== last) { out.push({ header: true, text: g }); last = g }
            out.push(list[i])
        }
        return out
    }
    function step(d) {
        var i = list.currentIndex + d
        while (i >= 0 && i < list.count && page.results[i].header) i += d
        if (i >= 0 && i < list.count) list.currentIndex = i
    }
    onResultsChanged: {      // start on the subtitle in use
        if (!results || !saved) return
        for (var i = 0; i < results.length; i++) if (results[i].id && results[i].id === saved.id) { list.currentIndex = i; return }
    }
    function choose(s) {
        var body = s.off ? { off: true } : { id: s.id, lang: s.lang, langName: s.langName, provider: s.provider, label: s.label, offset: 0, off: false }
        app.send("PUT", "/api/subtitles/saved/" + target.kind + "/" + target.id, body,
                 function () { app.toast(s.off ? "Subtitles off" : "Subtitle saved: " + (s.langName || s.lang) + " · " + (s.label || s.provider)); app.back() },
                 function (m) { app.toast(m) })
    }
    Column {
        x: Theme.edge; y: 70; spacing: 16
        Text { text: "Subtitles · " + (page.target.title || ""); color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold; width: 1700; elide: Text.ElideRight }
        Text { text: page.saved && !page.saved.off && page.saved.id ? "Now: " + (page.saved.langName || page.saved.lang) + " · " + (page.saved.label || page.saved.provider) : "Now: none";
               color: Theme.muted; font.pixelSize: 26 }
        Text { visible: page.message !== ""; text: page.message; color: Theme.gold; font.pixelSize: 26 }
    }
    ListView {
        id: list
        x: Theme.edge; y: 260; width: 1920 - 2 * Theme.edge; height: 1080 - 300
        clip: true; spacing: 8
        model: page.results || []
        highlightMoveDuration: 120
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            readonly property bool now: !!(page.saved && modelData.id && page.saved.id === modelData.id)
            width: list.width; height: modelData.header ? 60 : 76; radius: 12
            color: modelData.header ? "transparent" : (on ? Theme.textHi : Theme.navy850)
            Text {
                x: modelData.header ? 8 : 24; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48; elide: Text.ElideRight
                font.pixelSize: modelData.header ? 24 : 26; font.weight: modelData.header ? Font.DemiBold : Font.Normal
                color: modelData.header ? Theme.gold : (parent.on ? Theme.navy950 : Theme.textHi)
                text: modelData.header ? modelData.text
                      : modelData.off ? "✕  No subtitles"
                      : (parent.now ? "✓  " : "") + (modelData.label || modelData.langName || "") + (modelData.limited ? "  (daily limit reached)" : "") + (parent.now ? "  ·  now" : "")
            }
        }
        Keys.onPressed: (e) => {
            if (e.key === Qt.Key_Down) { page.step(1); e.accepted = true }
            else if (e.key === Qt.Key_Up) { page.step(-1); e.accepted = true }
            else if (Theme.isOk(e.key) && currentIndex >= 0 && !model[currentIndex].header) { page.choose(model[currentIndex]); e.accepted = true }
        }
    }
}
