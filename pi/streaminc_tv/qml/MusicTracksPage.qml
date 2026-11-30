import QtQuick

// An album, one of your playlists, or an aurral playlist (Made for you / Playlists: songs not in your library play
// as 30 s previews; "Get playlist" has aurral download the missing ones). Play, Shuffle, or OK on a song.
FocusScope {
    id: page
    property string kind: "album"          // album | playlist | discover
    property string itemId: ""
    property var t: null
    property string message: "Loading…"
    property bool saved: false
    readonly property int missing: t && kind === "discover" ? (t.total || 0) - (t.owned || 0) : 0

    Component.onCompleted: {
        var path = kind === "album" ? "/api/music/album/" + itemId : kind === "playlist" ? "/api/music/playlist/" + itemId
                 : "/api/music/discover/playlist/" + encodeURIComponent(itemId)
        app.get(path, function (r) { page.t = r; page.saved = !!r.saved; page.message = ""; buttons.focusFirst() }, function (m) { page.message = m })
    }
    function songs() { return t ? (t.songs || []) : [] }
    function info() {
        if (!t) return ""
        if (kind === "discover") {
            if (!t.total) return "Empty playlist"
            if (missing === 0) return "All " + t.total + " songs are in your library"
            if (!t.owned) return t.total + " songs · not downloaded yet (30 s previews)"
            return t.owned + " of " + t.total + " songs in your library · others: 30 s previews"
        }
        var sec = songs().reduce(function (a, s) { return a + (s.duration || 0) }, 0)
        return songs().length + " songs · " + Math.floor(sec / 60) + " min"
    }

    Text { visible: page.message !== ""; anchors.centerIn: parent; text: page.message; color: Theme.muted; font.pixelSize: 30 }
    Column {
        id: side
        visible: page.t !== null
        x: Theme.edge; y: 70; width: 560; spacing: 14
        Keys.onRightPressed: if (list.count) list.forceActiveFocus()     // → past the last button: the songs
        Rectangle {
            width: 420; height: 420; radius: 16; color: Theme.navy800; clip: true
            Text { anchors.centerIn: parent; text: "♪"; color: Theme.muted; font.pixelSize: 120; visible: cover.status !== Image.Ready }
            Image { id: cover; anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 600
                    source: page.t && page.t.cover ? api.asset(page.t.cover.replace("size=300", "size=600")) : "" }
        }
        Text { width: parent.width; text: page.t ? page.t.name || "" : ""; color: Theme.textHi; font.pixelSize: 40; font.weight: Font.Bold; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight }
        Text { width: parent.width; visible: text !== ""; color: Theme.muted; font.pixelSize: 26; elide: Text.ElideRight
               text: page.t ? [page.t.artist || page.t.curator || "", page.t.year || ""].filter(function (x) { return x }).join(" · ") : "" }
        Text { width: parent.width; text: page.info(); color: Theme.muted; font.pixelSize: 22; wrapMode: Text.Wrap }
        Item { width: 1; height: 6 }
        BtnRow {
            id: buttons
            focus: true
            Btn { text: "▶  Play"; primary: true; onClicked: app.playMusic(page.songs(), 0) }
            Btn { text: "⇄  Shuffle"; onClicked: app.playMusic(page.songs(), 0, true) }
            Btn { text: "↓  Get playlist"; visible: page.kind === "discover" && page.missing > 0 && !page.saved
                  onClicked: app.send("POST", "/api/music/discover/playlist/" + encodeURIComponent(page.itemId) + "/get", null,
                                      function () { page.saved = true; app.toast("Getting " + page.t.name + ": aurral downloads the " + page.missing + " missing songs") },
                                      function (m) { app.toast("Couldn't get it: " + m) }) }
            Keys.onDownPressed: (e) => { if (more.visible) more.forceActiveFocus(); e.accepted = true }
        }
        Text { visible: page.kind === "discover" && page.saved && page.missing > 0; text: "✓ Downloading in aurral"; color: Theme.accent; font.pixelSize: 24 }
        Btn { id: more; small: true; visible: !!(page.t && page.t.artistId); text: "More by " + (page.t ? page.t.artist : "")
              onClicked: app.push("MusicGridPage.qml", { mode: "artist", itemId: page.t.artistId })
              Keys.onUpPressed: buttons.focusFirst()
              Keys.onRightPressed: if (list.count) list.forceActiveFocus() }
    }
    ListView {
        id: list
        visible: page.t !== null
        x: Theme.edge + 600; y: 70; width: 1920 - x - Theme.edge; height: 1080 - 100
        clip: true; spacing: 4
        model: page.songs()
        highlightMoveDuration: 120
        preferredHighlightBegin: 200; preferredHighlightEnd: 700; highlightRangeMode: ListView.ApplyRange
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            property bool now: !!(app.nowSong && app.nowSong.id === modelData.id)
            width: list.width; height: 84; radius: 12
            color: on ? Theme.accent : (now ? Theme.navy700 : "transparent")
            Text { x: 20; width: 60; anchors.verticalCenter: parent.verticalCenter; text: parent.now ? "♪" : (modelData.track || index + 1)
                   color: parent.on ? Theme.navy950 : Theme.muted; font.pixelSize: 24 }
            Column {
                x: 90; width: parent.width - 90 - 130; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Text { width: parent.width; text: modelData.title; elide: Text.ElideRight; font.pixelSize: 28
                       color: parent.parent.on ? Theme.navy950 : (parent.parent.now ? Theme.accent : Theme.textHi) }
                Text { width: parent.width; elide: Text.ElideRight; font.pixelSize: 20; color: parent.parent.on ? Theme.navy800 : Theme.muted
                       visible: text !== ""
                       text: [modelData.artist && page.t && modelData.artist !== page.t.artist ? modelData.artist : "", modelData.preview ? "preview" : ""].filter(function (x) { return x }).join(" · ") }
            }
            Text { anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter }
                   text: modelData.duration ? app.musicTime(modelData.duration) : ""; color: parent.on ? Theme.navy950 : Theme.muted; font.pixelSize: 24 }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.playMusic(page.songs(), currentIndex); e.accepted = true } }
        Keys.onLeftPressed: buttons.focusFirst()
    }
}
