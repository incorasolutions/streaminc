import QtQuick

// Search your music library (mode "library") or find any artist / album to get (mode "find", aurral).
FocusScope {
    id: page
    property string mode: "library"
    property var sects: []
    property string shown: ""
    property bool busy: false
    Timer { id: debounce; interval: 600; onTriggered: page.search() }
    function search() {
        var q = kb.text.trim()
        if (q.length < 2) { sects = []; return }
        busy = true
        var path = mode === "find" ? "/api/music/catalog?q=" : "/api/music/search?q="
        app.get(path + encodeURIComponent(q), function (r) {
            if (kb.text.trim() !== q) return
            busy = false; shown = q
            var out = []
            if (mode === "find") {
                var ar = app.catalogArtistTiles(r.artists).map(function (t) { if (!t.subtitle) t.subtitle = "Open: albums & follow"; return t })
                if (ar.length) out.push({ title: "Artists", items: ar })
                var al = app.catalogAlbumTiles(r.albums, false)
                if (al.length) out.push({ title: "Albums  ·  OK = get", items: al })
            } else {
                var a = app.artistTiles(r.artists); if (a.length) out.push({ title: "Artists", items: a })
                var b = app.albumTiles(r.albums); if (b.length) out.push({ title: "Albums", items: b })
                var s = (r.songs || []).map(function (x) { return { go: "song", song: x, cover: x.cover, title: x.title, subtitle: [x.artist, x.album].filter(function (y) { return y }).join(" · ") } })
                if (s.length) out.push({ title: "Songs", items: s })
            }
            sects = out
        }, function (m) { busy = false; app.toast(m) })
    }
    Column {
        x: Theme.edge; y: 50; spacing: 20
        Text { text: page.mode === "find" ? "Get new music" : "Search music"; color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
        Text { visible: page.mode === "find"; width: 760; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 22
               text: "Find any artist or album. OK on an album gets it (aurral downloads it); open an artist to follow them for new releases." }
        Rectangle {
            width: kb.width; height: 84; radius: 16; color: Theme.navy850; border.color: Theme.navy600
            Text { x: 24; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48; elide: Text.ElideLeft
                   text: kb.text === "" ? (page.mode === "find" ? "Artist or album…" : "Artist, album or song…") : kb.text + "▏"
                   color: kb.text === "" ? Theme.muted : Theme.textHi; font.pixelSize: 32 }
        }
        Keyboard {
            id: kb; focus: true; doneText: "Search"
            onTextChanged: debounce.restart()
            onDone: { page.search(); if (rows.count) rows.forceActiveFocus() }
            Keys.onRightPressed: (e) => { if (rows.count) rows.forceActiveFocus() }
        }
    }
    ListView {
        id: rows
        footer: Item { width: 1; height: 260 }     // room under the last row: it shows whole
        x: 870; y: 50; width: 1920 - 870; height: 1080 - 50
        clip: true; spacing: 10
        highlightRangeMode: ListView.StrictlyEnforceRange; preferredHighlightBegin: 0; preferredHighlightEnd: 100
        model: page.sects
        delegate: MusicRow {
            width: rows.width
            title: modelData.title; items: modelData.items; focus: ListView.isCurrentItem
            onActivated: (item, index) => app.openMusic(item, index, modelData.items)
        }
        Keys.onLeftPressed: kb.forceActiveFocus()
    }
    Text {
        visible: page.busy || (page.shown !== "" && rows.count === 0)
        x: 900; y: 120; text: page.busy ? "Searching…" : "Nothing found for “" + page.shown + "”"; color: Theme.muted; font.pixelSize: 30
    }
}
