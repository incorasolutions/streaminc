import QtQuick

// mode "artists": every artist in your library; mode "artist": one artist's albums.
FocusScope {
    id: page
    property string mode: "artists"
    property string itemId: ""
    property string heading: mode === "artists" ? "Artists" : ""
    property string sub: ""
    property var tiles: []
    property string message: "Loading…"
    Component.onCompleted: {
        if (mode === "artists")
            app.get("/api/music/artists", function (r) { page.tiles = app.artistTiles(r.artists); page.sub = page.tiles.length + " artists"; page.done() }, function (m) { page.message = m })
        else
            app.get("/api/music/artist/" + itemId, function (a) {
                page.heading = a.name; page.tiles = app.albumTiles(a.albums).map(function (t) { t.subtitle = String((a.albums || []).filter(function (x) { return x.id === t.id })[0].year || ""); return t })
                page.sub = (a.albums || []).length + " albums"; page.done()
            }, function (m) { page.message = m })
    }
    function done() { message = tiles.length ? "" : "Nothing here."; grid.forceActiveFocus() }
    Column {
        x: Theme.edge; y: 60; spacing: 8
        Text { text: page.heading; color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
        Text { text: page.message || page.sub; color: Theme.muted; font.pixelSize: 26 }
    }
    GridView {
        id: grid
        x: Theme.edge - 10; y: 200; width: 1920 - 2 * Theme.edge + 20; height: 1080 - 200
        clip: true
        cellWidth: 290; cellHeight: 380
        model: page.tiles
        highlightMoveDuration: 150
        preferredHighlightBegin: 40; preferredHighlightEnd: 700; highlightRangeMode: GridView.ApplyRange
        delegate: Item {
            width: grid.cellWidth; height: grid.cellHeight
            MusicTile { x: 20; y: 20; item: modelData; focused: parent.GridView.isCurrentItem && grid.activeFocus }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.openMusic(page.tiles[currentIndex], currentIndex, page.tiles); e.accepted = true } }
    }
}
