import QtQuick

// A video from the YouTube page, played by mpv through yt-dlp (no account). Back stops it.
FocusScope {
    id: page
    property string url: ""
    property string title: ""
    focus: true
    Component.onCompleted: player.playYoutube(url, title, api.setting("hwdec") === "on" ? "auto-safe" : "no")
    Connections {
        target: player
        function onFinished(reason) {
            if (reason === "error" && player.position < 1) app.toast("The video couldn't play (YouTube didn't give it to the box).")
            app.back()
        }
    }
    Column {
        anchors.centerIn: parent; spacing: 18; width: 1500
        Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
               text: "▶  " + page.title; color: Theme.textHi; font.pixelSize: 40; font.weight: Font.Bold }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Loading the video from YouTube…"; color: Theme.muted; font.pixelSize: 28 }
    }
    Keys.onPressed: (e) => { if (Theme.isBack(e.key)) { player.stop(); e.accepted = true } }
}
