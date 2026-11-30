import QtQuick

// What's playing: cover, song, progress, controls and lyrics (synced when known). Back leaves it playing
// (Music shows "♪ Now playing"); ⏹ stops it. A movie or Live TV replaces the music.
FocusScope {
    id: page
    readonly property var song: app.nowSong
    property var lyrics: null
    property string lyricsFor: ""
    onSongChanged: loadLyrics()
    Component.onCompleted: { loadLyrics(); playBtn.forceActiveFocus() }
    function loadLyrics() {
        var s = song
        if (!s) return
        var key = s.id + (s.stream || "")
        if (key === lyricsFor) return
        lyricsFor = key; lyrics = null
        var path = s.stream ? "/api/music/lyrics-for?artist=" + encodeURIComponent(s.artist || "") + "&title=" + encodeURIComponent(s.title || "")
                              + "&album=" + encodeURIComponent(s.album || "") + (s.duration ? "&duration=" + s.duration : "")
                            : "/api/music/lyrics/" + s.id
        app.get(path, function (l) { if (page.lyricsFor === key) page.lyrics = l }, function () {})
    }
    function currentLine() {
        var l = lyrics
        if (!l || !l.synced || !l.lines) return -1
        var ms = player.position * 1000, cur = -1
        for (var i = 0; i < l.lines.length; i++) if ((l.lines[i].start === null || l.lines[i].start === undefined ? Infinity : l.lines[i].start) <= ms) cur = i
        return cur
    }
    function lyricWindow() {
        var l = lyrics
        if (!l || !l.lines || !l.lines.length) return []
        var cur = currentLine(), out = []
        var from = l.synced && cur >= 0 ? Math.max(0, cur - 2) : 0, to = l.synced && cur >= 0 ? Math.min(l.lines.length, cur + 5) : Math.min(8, l.lines.length)
        for (var i = from; i < to; i++) out.push({ text: l.lines[i].text || "♪", now: i === cur })
        return out
    }
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_MediaTogglePlayPause || e.key === Qt.Key_MediaPlay || e.key === Qt.Key_MediaPause) { player.command(["cycle", "pause"]); e.accepted = true }
        else if (e.key === Qt.Key_MediaNext) { player.command(["playlist-next"]); e.accepted = true }
        else if (e.key === Qt.Key_MediaPrevious) { player.command(["playlist-prev"]); e.accepted = true }
        else if (e.key === Qt.Key_MediaStop) { player.stop(); app.back(); e.accepted = true }
    }

    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; opacity: 0.18; asynchronous: true; sourceSize.width: 600
        source: page.song && page.song.cover ? api.asset(page.song.cover.replace("size=300", "size=600")) : ""
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#EB060C1C" } GradientStop { position: 1; color: "#B3060C1C" } } }
    Text { visible: !page.song; anchors.centerIn: parent; text: "Nothing is playing. Pick an album or press Shuffle all in Music."; color: Theme.muted; font.pixelSize: 30 }
    Row {
        visible: !!page.song
        x: Theme.edge; anchors.verticalCenter: parent.verticalCenter; spacing: 70
        Rectangle {
            width: 560; height: 560; radius: 20; color: Theme.navy800; clip: true
            Text { anchors.centerIn: parent; text: "♪"; color: Theme.muted; font.pixelSize: 160; visible: art.status !== Image.Ready }
            Image { id: art; anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 600
                    source: page.song && page.song.cover ? api.asset(page.song.cover.replace("size=300", "size=600")) : "" }
        }
        Column {
            width: 1920 - 2 * Theme.edge - 630; spacing: 12
            Text { width: parent.width; text: page.song ? page.song.title : ""; color: Theme.textHi; font.pixelSize: 56; font.weight: Font.Bold; elide: Text.ElideRight }
            Text { width: parent.width; text: page.song ? page.song.artist : ""; color: Theme.accent; font.pixelSize: 34; elide: Text.ElideRight }
            Text { width: parent.width; text: page.song ? page.song.album + (page.song.preview ? "  ·  30 s preview" : "") : ""; color: Theme.muted; font.pixelSize: 26; elide: Text.ElideRight }
            Item { width: 1; height: 16 }
            Rectangle {
                width: parent.width * 0.9; height: 10; radius: 5; color: Theme.navy700
                Rectangle { height: parent.height; radius: 5; color: Theme.accent; width: player.duration > 0 ? parent.width * Math.min(1, player.position / player.duration) : 0 }
            }
            Item {
                width: parent.width * 0.9; height: 34
                Text { text: app.musicTime(player.position); color: Theme.muted; font.pixelSize: 24 }
                Text { anchors.right: parent.right; text: app.musicTime(player.duration); color: Theme.muted; font.pixelSize: 24 }
            }
            BtnRow {
                id: controls
                Btn { text: "⏮"; onClicked: player.command(["playlist-prev"]) }
                Btn { id: playBtn; text: player.paused ? "▶  Play" : "❚❚  Pause"; primary: true; onClicked: player.command(["cycle", "pause"]) }
                Btn { text: "⏭"; onClicked: player.command(["playlist-next"]) }
                Btn { text: "−15"; onClicked: player.command(["seek", -15]) }
                Btn { text: "+30"; onClicked: player.command(["seek", 30]) }
                Btn { text: "⏹  Stop"; onClicked: { player.stop(); app.back() } }
            }
            Text {
                width: parent.width; elide: Text.ElideRight; color: Theme.muted; font.pixelSize: 22
                text: "Song " + (player.playlistPos + 1) + " of " + app.musicQueue.length
                      + (player.playlistPos + 1 < app.musicQueue.length ? "  ·  Next: " + app.musicQueue[player.playlistPos + 1].title : "")
            }
            Item { width: 1; height: 20 }
            Repeater {
                model: page.lyricWindow()
                Text { width: parent.width; text: modelData.text; elide: Text.ElideRight
                       color: modelData.now ? Theme.textHi : Theme.muted; font.pixelSize: modelData.now ? 34 : 26; font.weight: modelData.now ? Font.DemiBold : Font.Normal }
            }
        }
    }
}
