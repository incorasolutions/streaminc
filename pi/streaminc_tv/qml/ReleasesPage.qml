import QtQuick

// Choose a release (a version) to download: the bridge asks Radarr/Sonarr's indexers. For an episode:
// "This episode" or "Whole season" (season packs first). OK downloads the highlighted one.
// With Prowlarr2 on the bridge also "🔥 Watch & burn": watch it straight from a release of your burning indexers,
// not kept in the library, seeding off, deleted after you've watched it (or 48 h after you last played it).
FocusScope {
    id: page
    property string kind: "movie"           // "movie" (id = TMDB id) or "episode" (id = Sonarr episode id)
    property int itemId: 0
    property string title: ""
    property string subtitle: ""
    property string scope: "episode"         // episode | season | burn ("episode" = the movie itself, for movies)
    readonly property bool burnOn: app.features.burn === true
    readonly property bool burning: scope === "burn"
    property var rows: null
    property string message: ""
    property bool busy: false

    Component.onCompleted: load()
    function load() {
        rows = null; busy = true
        message = "Looking for releases… (the indexers can take a minute)"
        var q = kind === "episode" ? "?scope=" + scope : ""
        var path = burning ? "/api/burn/" + kind + "/" + itemId + "/releases" : "/api/" + kind + "/" + itemId + "/releases" + q
        app.get(path, function (r) {
            page.busy = false
            page.rows = r.releases || []
            page.message = (page.rows.length ? "" : "No releases found.")
                + (r.hidden ? (page.rows.length ? "" : " ") + r.hidden + " more left out by the download quality limit (" + r.limit + ")." : "")
            if (page.rows.length && !tabEp.activeFocus && !tabSeason.activeFocus && !tabBurn.activeFocus) list.forceActiveFocus()   // on the tabs: stay there (↓ to the list)
        }, function (m) { page.busy = false; page.rows = []; page.message = "Search failed: " + m })
    }
    function size(b) { return b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB" }
    function age(h) { return h < 48 ? Math.round(h) + " h" : Math.round(h / 24) + " days" }
    function grab(r) {
        if (burning) {
            app.toast("Getting it ready…")
            app.send("POST", "/api/burn/" + kind + "/" + itemId + "/start", { guid: r.guid, indexerId: r.indexerId, title: r.title, infoHash: r.infoHash || null },
                     function () { app.back(); app.push("BurnWaitPage.qml", { kind: page.kind, itemId: page.itemId, title: page.title, subtitle: page.subtitle }) },
                     function (m) { app.toast(m) })
            return
        }
        var q = kind === "episode" ? "?scope=" + scope : ""
        app.toast("Starting the download…")
        app.send("POST", "/api/" + kind + "/" + itemId + "/grab" + q, { guid: r.guid, indexerId: r.indexerId },
                 function () { app.toast("Downloading: " + (r.quality || "") + " · " + size(r.size)); app.back() },
                 function (m) { app.toast(m) })
    }

    Column {
        x: Theme.edge; y: 60; spacing: 14
        Text { text: page.burning ? "🔥 Watch & burn" : "Choose a release"; color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
        Text { text: [page.title, page.subtitle].filter(function (x) { return x }).join(" · "); color: Theme.muted; font.pixelSize: 26; width: 1700; elide: Text.ElideRight }
        Row {
            id: tabs
            visible: page.kind === "episode" || page.burnOn
            spacing: 16
            Btn { id: tabEp; small: true; text: page.kind === "episode" ? "This episode" : "Download"; primary: page.scope === "episode"; focus: tabs.visible && !page.burning
                  onClicked: { page.scope = "episode"; page.load() }
                  KeyNavigation.right: page.kind === "episode" ? tabSeason : tabBurn }
            Btn { id: tabSeason; small: true; visible: page.kind === "episode"; text: "Whole season"; primary: page.scope === "season"
                  onClicked: { page.scope = "season"; page.load() }
                  KeyNavigation.left: tabEp; KeyNavigation.right: tabBurn }
            Btn { id: tabBurn; small: true; visible: page.burnOn; text: "🔥 Watch & burn"; primary: page.burning; focus: page.burning
                  onClicked: { page.scope = "burn"; page.load() }
                  KeyNavigation.left: page.kind === "episode" ? tabSeason : tabEp }
            Keys.onDownPressed: (e) => { if (list.count) list.forceActiveFocus(); e.accepted = true }
        }
        Text { visible: page.burning; width: 1700; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 22
               text: "Watch it without keeping it: not added to your library, no seeding, deleted after you've watched it (or 48 hours after you last played it)." }
        Text { visible: page.message !== ""; text: page.message; color: page.message.indexOf("failed") >= 0 ? "#FF8A80" : Theme.gold; font.pixelSize: 26; width: 1700; wrapMode: Text.Wrap }
    }
    ListView {
        id: list
        x: Theme.edge; y: tabs.visible ? (page.burning ? 340 : 300) : 230; width: 1920 - 2 * Theme.edge; height: 1080 - y - 30
        clip: true; spacing: 8
        model: page.rows || []
        highlightMoveDuration: 120
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            width: list.width; height: 112; radius: 12
            color: on ? Theme.textHi : Theme.navy850
            opacity: modelData.approved || on ? 1 : 0.7
            Column {
                x: 24; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48; spacing: 6
                Text {
                    width: parent.width; elide: Text.ElideRight; font.pixelSize: 28; font.weight: Font.DemiBold
                    color: parent.parent.on ? Theme.navy950 : Theme.textHi
                    text: [(modelData.fullSeason ? "Season pack" : ""), modelData.quality || "?", page.size(modelData.size || 0),
                           (modelData.seeders !== null && modelData.seeders !== undefined ? "▲ " + modelData.seeders : ""),
                           modelData.indexer || "", page.age(modelData.ageHours || 0),
                           ((modelData.audio || []).length ? "🔊 " + modelData.audio.join(", ") + (modelData.dubbed ? " · dub" : "") : ""),
                           (modelData.preferredAudio ? "★ your audio" : "")].filter(function (x) { return x }).join("   ·   ")
                }
                Text {
                    width: parent.width; elide: Text.ElideMiddle; font.pixelSize: 22
                    color: parent.parent.on ? Theme.navy700 : Theme.muted
                    text: modelData.title + (!modelData.approved && (modelData.rejections || []).length ? "   —   " + modelData.rejections[0] : "")
                }
            }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { page.grab(model[currentIndex]); e.accepted = true } }
        Keys.onUpPressed: (e) => { if (currentIndex > 0) currentIndex--; else if (tabs.visible) (page.burning ? tabBurn : tabEp).forceActiveFocus() }
    }
}
