import QtQuick

// An episode from Continue watching: like a movie, it opens first — Resume where you stopped, or Play from start
// (maybe you fell asleep), Subtitles, or All episodes.
FocusScope {
    id: page
    property var entry: ({})                    // the Continue watching entry: target, positionMs, durationMs, upNext
    readonly property var target: entry.target || ({})
    property var series: null
    property var ep: null
    readonly property real resumeAt: entry.upNext ? 0 : Math.max(0, (entry.positionMs || 0) / 1000 - 5)
    focus: true
    Component.onCompleted: {
        buttons.focusFirst()
        if (target.parentTvdbId) app.get("/api/series/" + target.parentTvdbId, function (s) {
            page.series = s
            for (var i = 0; i < (s.seasons || []).length; i++)
                for (var j = 0; j < (s.seasons[i].episodes || []).length; j++)
                    if (s.seasons[i].episodes[j].id === target.id) page.ep = s.seasons[i].episodes[j]
        }, function () {})
    }
    function extra() { return { year: ep && ep.airDate ? String(ep.airDate).slice(0, 4) : (series && series.year ? String(series.year) : ""), overview: ep ? ep.overview || "" : "" } }

    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.45
        source: page.ep && page.ep.still ? api.asset(page.ep.still) : (page.series && page.series.fanart ? api.asset(page.series.fanart) : ""); sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#F8060C1C" } GradientStop { position: 0.75; color: "#A0060C1C" } GradientStop { position: 1; color: "#30060C1C" } } }
    Column {
        x: Theme.edge; y: 150; width: 1250; spacing: 24
        Text { text: page.series ? page.series.title : (page.target.title || ""); color: Theme.muted; font.pixelSize: 34 }
        Text {
            width: parent.width; wrapMode: Text.Wrap; color: Theme.textHi; font.pixelSize: 60; font.weight: Font.Bold
            text: page.ep ? "S" + page.ep.seasonNumber + " · E" + page.ep.episodeNumber + "   " + (page.ep.title || "") : (page.target.title || "")
        }
        Text { visible: !!(page.ep && page.ep.airDate); text: page.ep ? page.ep.airDate : ""; color: Theme.gold; font.pixelSize: 26 }
        Text { width: parent.width; visible: text !== ""; text: page.ep ? page.ep.overview || "" : ""; color: Theme.textBody; font.pixelSize: 28; wrapMode: Text.Wrap; maximumLineCount: 5; elide: Text.ElideRight }
        Item {
            visible: page.resumeAt > 0 && (page.entry.durationMs || 0) > 0
            width: 700; height: 34
            Rectangle { width: parent.width; height: 8; radius: 4; color: Theme.navy700; anchors.verticalCenter: parent.verticalCenter
                Rectangle { height: parent.height; radius: 4; color: Theme.accent; width: parent.width * Math.min(1, (page.entry.positionMs || 0) / Math.max(1, page.entry.durationMs || 1)) } }
        }
        BtnRow {
            id: buttons
            Btn { text: page.resumeAt > 0 ? "▶  Resume " + Theme.time(page.resumeAt) : "▶  Play"; primary: true
                  onClicked: app.play(page.target, page.resumeAt, page.extra()) }
            Btn { text: "Play from start"; visible: page.resumeAt > 0; onClicked: app.play(page.target, 0, page.extra()) }
            Btn { text: "Subtitles"; onClicked: app.push("SubtitlesPage.qml", { target: page.target }) }
            Btn { text: "All episodes"; visible: !!page.target.parentTvdbId
                  onClicked: app.push("DetailsPage.qml", { kind: "series", tvdbId: page.target.parentTvdbId, tmdbId: page.series ? page.series.tmdbId || 0 : 0 }) }
        }
    }
}
