import QtQuick

// Watching a channel. ↑/↓ or CH+/CH−: other channels · digits: a channel number · OK: the channel list ·
// Menu/Info: the picture (16:9 stretch by default, zoom, or as broadcast) for this channel · Back: leave.
FocusScope {
    id: page
    property var channels: []
    property int index: 0
    property bool listOpen: false
    property string digits: ""
    property bool info: true
    readonly property var current: channels[index] || ({})
    readonly property var modes: ["stretch", "zoom", "fit"]
    readonly property var modeNames: ({ stretch: "16:9", zoom: "Zoom", fit: "As broadcast" })
    property string mode: "stretch"

    function tune(i) {
        if (!channels.length) return
        index = ((i % channels.length) + channels.length) % channels.length
        var ch = channels[index]
        mode = api.setting("picture." + ch.id) || "stretch"
        video.setAspect(mode)
        video.play(api.relay("/live/stream/" + encodeURIComponent(ch.id)), 0)
        api.setSetting("liveChannel", ch.id)
        info = true; infoTimer.restart()
    }
    Component.onCompleted: { api.setSetting("playing", "1"); video.visible = true; tune(index) }
    Component.onDestruction: { video.stop(); video.visible = false; video.setAspect("fit"); api.setSetting("playing", "") }

    readonly property var video: app.video
    Connections {
        target: page.video
        function onEnded(reason) { if (reason === "error") app.toast("Tvheadend couldn't play this channel (no free tuner, or no access).") }
    }
    Timer { id: infoTimer; interval: 5000; onTriggered: page.info = false }
    Timer { id: digitTimer; interval: 1500; onTriggered: {
        for (var i = 0; i < page.channels.length; i++) if (String(page.channels[i].number) === page.digits) { page.tune(i); break }
        page.digits = ""
    } }

    Item { id: keys; focus: true }
    Keys.onPressed: (e) => {
        if (page.listOpen) return
        var k = e.key
        if (Theme.isBack(k)) { video.stop(); app.back() }
        else if (k === Qt.Key_Up || k === Qt.Key_PageUp || k === Qt.Key_ChannelUp) tune(index - 1)
        else if (k === Qt.Key_Down || k === Qt.Key_PageDown || k === Qt.Key_ChannelDown) tune(index + 1)
        else if (Theme.isOk(k)) { listOpen = true; chList.currentIndex = index; chList.forceActiveFocus() }
        else if (Theme.isMenu(k) || k === Qt.Key_Right) {
            mode = modes[(modes.indexOf(mode) + 1) % modes.length]
            video.setAspect(mode); api.setSetting("picture." + current.id, mode)
            app.toast("Picture: " + modeNames[mode])
        }
        else if (k === Qt.Key_Left) { info = true; infoTimer.restart() }
        else if (k >= Qt.Key_0 && k <= Qt.Key_9) { digits += String(k - Qt.Key_0); digitTimer.restart() }
        else return
        e.accepted = true
    }

    Rectangle {
        visible: page.info || page.digits !== ""
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 220
        gradient: Gradient { GradientStop { position: 0; color: "#00000000" } GradientStop { position: 1; color: "#E0000000" } }
        Column {
            x: Theme.edge; y: 60; spacing: 8
            Text { text: page.digits !== "" ? page.digits + "…" : ((page.current.number ? page.current.number + "  " : "") + (page.current.name || "")); color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
            Text { visible: !!page.current.now; text: page.current.now ? Theme.clock(page.current.now.start) + "–" + Theme.clock(page.current.now.stop) + "  " + page.current.now.title : ""; color: Theme.textBody; font.pixelSize: 28 }
            Text { visible: !!page.current.next; text: page.current.next ? "Next " + Theme.clock(page.current.next.start) + "  " + page.current.next.title : ""; color: Theme.muted; font.pixelSize: 24 }
        }
    }
    Rectangle {
        visible: page.listOpen
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        width: 700; color: "#F00A1530"
        ListView {
            id: chList
            anchors.fill: parent; anchors.margins: 40
            clip: true; spacing: 6
            model: page.channels
            highlightMoveDuration: 100
            preferredHighlightBegin: 300; preferredHighlightEnd: 600; highlightRangeMode: ListView.ApplyRange
            delegate: Rectangle {
                property bool on: ListView.isCurrentItem && chList.activeFocus
                width: chList.width; height: 84; radius: 10
                color: on ? Theme.textHi : (index === page.index ? Theme.navy600 : "transparent")
                Column {
                    x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36
                    Text { text: (modelData.number ? modelData.number + "  " : "") + modelData.name; color: parent.parent.on ? Theme.navy950 : Theme.textHi; font.pixelSize: 26; elide: Text.ElideRight; width: parent.width }
                    Text { text: modelData.now ? modelData.now.title : ""; color: parent.parent.on ? Theme.navy700 : Theme.muted; font.pixelSize: 20; elide: Text.ElideRight; width: parent.width }
                }
            }
            Keys.onPressed: (e) => {
                if (Theme.isOk(e.key)) { page.listOpen = false; page.tune(currentIndex); keys.forceActiveFocus() }
                else if (Theme.isBack(e.key)) { page.listOpen = false; keys.forceActiveFocus() }
                else return
                e.accepted = true
            }
        }
    }
}
