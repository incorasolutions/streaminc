import QtQuick

// One season's episodes, on their own page (the series page stays short: seasons, then Cast & crew and the rest).
// OK: play (or download & play: back on the series page, it starts by itself); →: choose a release / subtitles.
FocusScope {
    id: page
    property var host                       // the series page: its episodes and what OK / → do
    property int focusId: 0                 // open on this episode (from Continue watching)
    readonly property int at: list.currentIndex
    readonly property var eps: host ? host.seasonEpisodes() : []
    focus: true
    Component.onCompleted: {
        var i = -1                                   // the one asked for, else the one in progress, else the first not watched yet
        for (var f = 0; f < eps.length && focusId; f++) if (eps[f].id === focusId) i = f
        for (var k = 0; k < eps.length && i < 0; k++) if (app.progressOf("episode", eps[k].id)) i = k
        for (k = 0; k < eps.length && i < 0; k++) if (!app.watched("episode", eps[k].id)) i = k
        if (i < 0) i = 0
        list.currentIndex = i; list.forceActiveFocus()
    }
    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.25
        source: page.host && page.host.d && page.host.d.fanart ? api.asset(page.host.d.fanart) : ""; sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; color: "#D8060C1C" }
    Column {
        x: Theme.edge; y: 56; spacing: 8
        Text { text: page.host && page.host.d ? page.host.d.title : ""; color: Theme.muted; font.pixelSize: 30 }
        Text { text: page.host ? (page.host.season === 0 ? "Specials" : "Season " + page.host.season) + "  ·  " + page.eps.length + " episodes" : ""
               color: Theme.textHi; font.pixelSize: 48; font.weight: Font.Bold }
    }
    ListView {
        id: list
        x: Theme.edge; y: 200; width: 1920 - 2 * Theme.edge; height: 1080 - 230
        clip: true; spacing: 10
        model: page.eps
        highlightMoveDuration: 150
        preferredHighlightBegin: 140; preferredHighlightEnd: 700; highlightRangeMode: ListView.ApplyRange
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            property var prog: app.progressOf("episode", modelData.id)
            width: list.width; height: 150; radius: 14
            color: on ? Theme.navy700 : Theme.navy850
            border.width: on ? 3 : 0; border.color: Theme.textHi
            Image {
                id: still; x: 12; y: 12; width: 224; height: 126; fillMode: Image.PreserveAspectCrop; asynchronous: true
                source: modelData.still ? api.asset(modelData.still) : ""; sourceSize.width: 400
            }
            Column {
                anchors { left: still.right; leftMargin: 26; right: parent.right; rightMargin: 26; verticalCenter: parent.verticalCenter }
                spacing: 8
                Text {
                    width: parent.width; elide: Text.ElideRight; font.pixelSize: 30; color: Theme.textHi; font.weight: Font.DemiBold
                    text: modelData.episodeNumber + ". " + (modelData.title || "Episode " + modelData.episodeNumber) + (app.watched("episode", modelData.id) ? "   ✓" : "")
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; font.pixelSize: 23
                    color: modelData.hasFile ? Theme.accent : Theme.muted
                    text: (modelData.hasFile ? (parent.parent.prog ? "Resume " + Theme.time(parent.parent.prog.positionMs / 1000) : "On the server") + "  ·  →: subtitles"
                                             : (modelData.downloading ? "Downloading" : (app.canDownload ? "OK: download & play  ·  →: choose a release" + (app.features.burn === true ? " · 🔥 watch & burn" : "") : "Not on the server")))
                          + (modelData.airDate ? "   ·   " + modelData.airDate : "")
                }
                Text { width: parent.width; visible: text !== ""; text: modelData.overview || ""; color: Theme.textBody; font.pixelSize: 21; elide: Text.ElideRight }
            }
        }
        Keys.onPressed: (e) => {
            if (currentIndex < 0) return
            var ep = model[currentIndex]
            if (Theme.isOk(e.key)) {
                if (!ep.hasFile) app.back()                 // download & play: the series page shows the progress
                page.host.openEpisode(ep); e.accepted = true
            } else if (Theme.isMenu(e.key) || e.key === Qt.Key_Right) { e.accepted = page.host.episodeMore(ep) }
        }
    }
}
