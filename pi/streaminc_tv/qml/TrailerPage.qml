import QtQuick

// A trailer from YouTube, played by mpv through yt-dlp (no account). Back stops it.
FocusScope {
    id: page
    property string youtubeKey: ""
    property string title: ""
    property bool failed: false
    focus: true
    Component.onCompleted: player.playTrailer("https://www.youtube.com/watch?v=" + youtubeKey, title, api.setting("hwdec") === "on" ? "auto-safe" : "no")
    Connections {
        target: player
        function onFinished(reason) {
            if (reason === "error" && player.position < 1) { page.failed = true; app.toast("The trailer couldn't play (YouTube didn't give it to the box).") }
            app.back()
        }
    }
    Column {
        anchors.centerIn: parent; spacing: 18
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "▶  " + page.title; color: Theme.textHi; font.pixelSize: 40; font.weight: Font.Bold }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Loading the trailer from YouTube…"; color: Theme.muted; font.pixelSize: 28 }
    }
    Keys.onPressed: (e) => { if (Theme.isBack(e.key)) { player.stop(); e.accepted = true } }
}
