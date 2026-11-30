import QtQuick

// Any artist (aurral's catalog): follow them (their new releases download by themselves) and get albums.
FocusScope {
    id: page
    property string artistId: ""
    property var a: null
    property var albums: []
    property bool following: false
    property string message: "Loading…"
    Component.onCompleted: app.get("/api/music/catalog/artist/" + encodeURIComponent(artistId), function (p) {
        page.a = p.artist; page.following = !!p.artist.following; page.albums = app.catalogAlbumTiles(p.albums, false)
        page.message = ""
        if (!page.following) follow.forceActiveFocus(); else row.forceActiveFocus()
    }, function (m) { page.message = m })

    Text { visible: page.message !== ""; anchors.centerIn: parent; text: page.message; color: Theme.muted; font.pixelSize: 30 }
    Row {
        visible: page.a !== null
        x: Theme.edge; y: 70; spacing: 40
        Rectangle {
            width: 240; height: 240; radius: 120; color: Theme.navy800; clip: true
            Text { anchors.centerIn: parent; text: page.a ? (page.a.name || "?").charAt(0) : ""; color: Theme.muted; font.pixelSize: 90; visible: pic.status !== Image.Ready }
            Image { id: pic; anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 300
                    source: page.a && page.a.image ? api.asset(page.a.image) : "" }
        }
        Column {
            width: 1920 - 2 * Theme.edge - 280; spacing: 14
            Text { text: page.a ? page.a.name : ""; color: Theme.textHi; font.pixelSize: 52; font.weight: Font.Bold }
            Text { width: parent.width; visible: text !== ""; text: page.a ? page.a.overview || "" : ""; color: Theme.textBody; font.pixelSize: 22
                   wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight }
            Text { visible: page.following; text: "★ Following: new releases download by themselves"; color: Theme.accent; font.pixelSize: 26 }
            Btn {
                id: follow
                visible: !page.following; primary: true; text: "★  Follow (new releases)"
                onClicked: app.send("POST", "/api/music/request", { kind: "artist", id: page.artistId, title: page.a.name, cover: page.a.image },
                                    function () { page.following = true; app.toast("Following " + page.a.name + ": aurral will get their new releases"); row.forceActiveFocus() },
                                    function (m) { app.toast("Couldn't follow: " + m) })
                Keys.onDownPressed: row.forceActiveFocus()
            }
        }
    }
    MusicRow {
        id: row
        visible: page.a !== null
        y: 400
        title: "Albums  ·  OK = get"
        items: page.albums
        onActivated: (item, index) => app.openMusic(item, index, page.albums)
        Keys.onUpPressed: if (follow.visible) follow.forceActiveFocus()
    }
}
