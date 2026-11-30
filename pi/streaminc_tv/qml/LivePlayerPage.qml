import QtQuick

// Watching Live TV: mpv plays every channel as one list (↑/↓, CH+/CH- change channel; OK shows the list;
// Menu: 16:9 or as broadcast). Back returns here and to the channel list.
FocusScope {
    id: page
    property var channels: []
    property int index: 0
    Component.onCompleted: {
        var list = channels.map(function (c) { return { number: c.number || "", name: c.name || "", url: api.relay("/live/stream/" + encodeURIComponent(c.id)) } })
        api.setSetting("playing", "1")
        player.playLive(JSON.stringify(list), index, api.setting("livePicture") || "stretch", api.setting("hwdec") === "on" ? "auto-safe" : "no")
    }
    Component.onDestruction: { if (player.running) player.stop() }
    Connections {
        target: player
        function onChanged() {
            var i = player.playlistPos
            if (i >= 0 && i < page.channels.length && api.setting("liveChannel") !== page.channels[i].id) api.setSetting("liveChannel", page.channels[i].id)
        }
        function onFinished(reason) {
            api.setSetting("playing", "")
            if (reason === "error") app.toast("Tvheadend couldn't play this channel (no free tuner, or no access).")
            app.back()
        }
    }
    Rectangle { anchors.fill: parent; color: "black" }
    Text { anchors.centerIn: parent; text: "Live TV"; color: Theme.muted; font.pixelSize: 34 }
    focus: true
    Keys.onPressed: (e) => { if (Theme.isBack(e.key)) { if (player.running) player.stop(); else app.back(); e.accepted = true } }
}
