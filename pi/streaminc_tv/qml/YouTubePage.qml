import QtQuick

// YouTube without an account: search with the on-screen keyboard (yt-dlp on the box), OK plays the video in the
// player (its bar for seeking, Back stops). Opens on your last search.
FocusScope {
    id: page
    property var results: []
    property string shown: ""
    property bool busy: false
    property string error: ""
    readonly property int kbAt: kb.current
    Timer { id: debounce; interval: 900; onTriggered: page.search() }
    function search() {
        var q = kb.text.trim()
        if (q.length < 2 || q === page.shown) return
        page.busy = true; page.error = ""
        var r = api.youtubeSearch(q)
        r.finished.connect(function (ok, payload) {
            if (kb.text.trim() !== q) return
            page.busy = false
            if (!ok) { page.error = payload; return }
            page.results = JSON.parse(payload); page.shown = q
            api.setSetting("youtubeLast", q)
        })
    }
    function play(v) {
        if (v) app.push("YouTubePlayPage.qml", { url: v.url, title: v.title })
    }
    Component.onCompleted: { var last = api.setting("youtubeLast"); if (last) { kb.text = last; search() } }
    TopBar { id: top; current: "youtube"; Keys.onDownPressed: kb.forceActiveFocus() }
    Column {
        x: Theme.edge; y: 150; spacing: 24
        Rectangle {
            width: kb.width; height: 84; radius: 16; color: Theme.navy850; border.color: Theme.navy600
            Text { x: 24; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48; elide: Text.ElideLeft
                   text: kb.text === "" ? "Search YouTube…" : kb.text + "▏"; color: kb.text === "" ? Theme.muted : Theme.textHi; font.pixelSize: 32 }
        }
        Keyboard {
            id: kb; focus: true; doneText: "Search"
            onTextChanged: debounce.restart()
            onDone: { debounce.stop(); page.search(); if (grid.count) grid.forceActiveFocus() }
            onExitRight: if (grid.count) grid.forceActiveFocus()
            onExitUp: top.focusIt()
        }
    }
    GridView {
        id: grid
        objectName: "youtubeGrid"
        x: 870; y: 150; width: 1920 - 870 - 40; height: 1080 - 150
        cellWidth: 340; cellHeight: 300
        clip: true
        model: page.results
        highlightRangeMode: GridView.StrictlyEnforceRange; preferredHighlightBegin: 0; preferredHighlightEnd: 300
        footer: Item { width: 1; height: 200 }
        delegate: Item {
            width: grid.cellWidth; height: grid.cellHeight
            readonly property bool on: GridView.isCurrentItem && grid.activeFocus
            Rectangle {
                id: frame
                width: 320; height: 180; radius: 12; color: Theme.navy800; clip: true
                border.width: on ? 4 : 0; border.color: Theme.textHi
                scale: on ? 1.05 : 1.0
                Behavior on scale { NumberAnimation { duration: 120 } }
                Image { anchors.fill: parent; anchors.margins: frame.border.width; source: modelData.thumb
                        fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 480 }
                Rectangle {
                    visible: modelData.duration !== ""
                    anchors { right: parent.right; bottom: parent.bottom; margins: 10 }
                    width: dur.width + 14; height: dur.height + 6; radius: 6
                    color: modelData.duration === "LIVE" ? "#cc2222" : "#cc000000"
                    Text { id: dur; anchors.centerIn: parent; text: modelData.duration; color: "white"; font.pixelSize: 20 }
                }
            }
            Text { y: 192; width: 320; text: modelData.title; color: on ? Theme.textHi : Theme.textBody
                   font.pixelSize: 22; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; font.weight: Font.DemiBold }
            Text { y: 252; width: 320; text: [modelData.channel, modelData.views].filter(Boolean).join(" · ")
                   color: Theme.muted; font.pixelSize: 18; elide: Text.ElideRight }
        }
        Keys.onPressed: (e) => {
            if (Theme.isOk(e.key)) { page.play(page.results[currentIndex]); e.accepted = true }
            else if (e.key === Qt.Key_Left && currentIndex % 3 === 0) { kb.forceActiveFocus(); e.accepted = true }
            else if (e.key === Qt.Key_Up && currentIndex < 3) { top.focusIt(); e.accepted = true }
        }
    }
    Text {
        visible: page.busy || page.error !== "" || (page.shown !== "" && grid.count === 0)
        x: 900; y: 200; width: 940; wrapMode: Text.Wrap
        text: page.busy ? "Searching YouTube…" : page.error !== "" ? page.error : "Nothing found for “" + page.shown + "”"
        color: Theme.muted; font.pixelSize: 30
    }
}
