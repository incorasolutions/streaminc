import QtQuick

// Music (the bridge's Music add-on: aurral, Navidrome…): your library, and with aurral also Discover
// (Made for you, playlists, new releases, news, artists) and Get new music. Music plays while you browse.
FocusScope {
    id: page
    property var home: null
    property var disc: null
    property var requested: []
    property string message: "Loading music…"
    readonly property bool canGet: app.features.musicRequests === true

    Component.onCompleted: {
        top.focusIt()                        // the top bar keeps the remote; ↓ the buttons and rows
        app.get("/api/music/home", function (h) {
            page.home = h; page.message = h && h.enabled === false ? "Music isn't set up. On the bridge setup page, fill in \"Music\"." : ""
        }, function (m) { page.message = m })
        if (canGet) {
            app.get("/api/music/discover", function (d) { page.disc = d }, function () {})
            loadRequested()
        }
    }
    function loadRequested() {
        app.get("/api/music/requests", function (r) {
            var n = r.requests || []
            if (JSON.stringify(n) !== JSON.stringify(page.requested)) page.requested = n      // unchanged: rows stay put
        }, function () {})
    }
    property var sects: []
    function rebuild() { var i = rows.currentIndex; sects = sections(); rows.currentIndex = Math.max(0, Math.min(i, sects.length - 1)) }
    onHomeChanged: rebuild()
    onDiscChanged: rebuild()
    onRequestedChanged: rebuild()
    Timer { interval: 30000; repeat: true; running: page.canGet; onTriggered: page.loadRequested() }

    function sections() {
        var h = home, d = disc, out = []
        if (!h || h.enabled === false) return out
        function add(title, items) { if (items && items.length) out.push({ kind: "row", title: title, items: items }) }
        add("Requested", requested.map(function (r) {
            var badge = r.state === "ready" ? "✓ " : r.state === "downloading" ? "↓ " : r.state === "following" ? "★ " : "… "
            return r.kind === "artist" ? { go: "catalogArtist", id: r.id, cover: r.cover, title: r.title || r.artist, subtitle: badge + r.status, round: true }
                                       : { go: "note", note: (r.title || "") + ": " + r.status, cover: r.cover, title: r.title || r.artist, subtitle: badge + r.status }
        }))
        function lists(l) { return (l || []).map(function (p) { return { go: "discover", id: p.id, cover: p.cover, title: p.name, subtitle: p.subtitle || "" } }) }
        var mixes = (h.mixes || []).map(function (p) { return { go: "playlist", id: p.id, cover: p.cover, title: p.name, subtitle: p.subtitle || "" } })
        add("Made for you", mixes.concat(d ? lists(d.madeForYou) : []))
        add("Recently added", app.albumTiles(h.newest))
        if (d) {
            add("Playlists", lists(d.playlists))
            add("Recent & upcoming releases  ·  OK = get", app.catalogAlbumTiles(d.releases, true))
            add("Artist news", (d.news || []).map(function (n) { return { go: "note", note: (n.description || n.title).slice(0, 280), cover: n.image, title: n.title, subtitle: n.source || "" } }))
            add("Recommended", app.catalogArtistTiles(d.recommended))
        }
        add("Most played", app.albumTiles(h.frequent))
        add("Recently played", app.albumTiles(h.recent))
        if (d) {
            add("Trending artists", app.catalogArtistTiles(d.trending))
            ;(d.genres || []).forEach(function (g) { add(g.title, app.catalogArtistTiles(g.artists)) })
        }
        add("Random picks", app.albumTiles(h.random))
        add("Your playlists", (h.playlists || []).map(function (p) { return { go: "playlist", id: p.id, cover: p.cover, title: p.name, subtitle: p.songCount ? p.songCount + " songs" : "" } }))
        return out
    }

    TopBar { id: top; current: "music"; Keys.onDownPressed: br.focusFirst() }
    Text { visible: page.message !== ""; x: Theme.edge; y: 360; text: page.message; color: Theme.muted; font.pixelSize: 30 }
    Column {
        id: head
        x: Theme.edge; y: top.height + 6; spacing: 16
        Text { text: "Music"; color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
        BtnRow {
            id: br
            focus: true
            Btn { text: "⇄  Shuffle all"; primary: true
                  onClicked: app.get("/api/music/random?size=100", function (r) { app.playMusic(r.songs || [], 0) }) }
            Btn { text: "🔍  Search"; onClicked: app.push("MusicSearchPage.qml") }
            Btn { text: "Artists"; onClicked: app.push("MusicGridPage.qml", { mode: "artists" }) }
            Btn { text: "+  Get new music"; visible: page.canGet; onClicked: app.push("MusicFindPage.qml") }
            Btn { text: "♪  Now playing"; visible: app.musicOn; onClicked: app.push("NowPlayingPage.qml") }
            Keys.onUpPressed: top.focusIt()
            Keys.onDownPressed: if (rows.count) rows.forceActiveFocus()
        }
    }
    ListView {
        id: rows
        objectName: "musicRows"
        footer: Item { width: 1; height: 260 }     // room under the last row: it shows whole
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 30; bottom: parent.bottom }
        clip: true
        model: page.sects
        highlightRangeMode: ListView.ApplyRange; preferredHighlightBegin: 0; preferredHighlightEnd: 300
        highlightMoveDuration: 200
        delegate: MusicRow {
            width: rows.width
            focus: ListView.isCurrentItem
            title: modelData.title; items: modelData.items
            onActivated: (item, index) => app.openMusic(item, index, modelData.items)
        }
        Keys.onUpPressed: (e) => { if (currentIndex > 0) currentIndex--; else br.focusFirst() }
    }
}
