import QtQuick

// The box menu → Update the system: Debian / Raspberry Pi OS updates (apt update + upgrade, on the real system disk
// when it is protected), streaminc's own update from the bridge, and a restart when an update needs one.
FocusScope {
    id: page
    property var st: ({})
    property bool starting: false
    property var appUpdate: null
    property bool appUpdating: false
    readonly property bool running: starting || st.state === "running"
    readonly property bool restartOffered: st.state === "done" && !!st.restart
    readonly property string messageText: starting && st.state !== "running" ? "Starting…"
        : !st.state ? "No update started from here yet."
        : (st.state === "running" ? "⟳ " : st.state === "failed" ? "⚠ " : "✓ ") + st.message
          + (st.state !== "running" && st.at ? "   (" + when(st.at) + ")" : "")
    function refresh() {
        try { st = JSON.parse(api.osUpdateStatus() || "{}") } catch (e) { st = {} }
        if (st.state === "running") starting = false
    }
    function start() {
        if (running) return
        starting = true
        app.handle(api.osUpdate(), function () { page.refresh() }, function (m) { page.starting = false; app.toast(m) })
    }
    function when(t) { return t ? Qt.formatDateTime(new Date(t * 1000), "d MMM yyyy, HH:mm") : "" }
    Component.onCompleted: {
        refresh()
        app.handle(api.checkUpdate(), function (u) { page.appUpdate = u }, function () {})
        col.focusFirst()
    }
    Timer { interval: 2000; repeat: true; running: true; onTriggered: page.refresh() }
    onRestartOfferedChanged: if (restartOffered) restartBtn.forceActiveFocus()   // the update finished: OK restarts

    Column {
        id: col
        x: Theme.edge; y: 140; spacing: 26
        function items() { var o = []; for (var i = 0; i < children.length; i++) if (children[i].visible && children[i].hasOwnProperty("clicked")) o.push(children[i]); return o }
        function focusFirst() { var it = items(); if (it.length) it[0].forceActiveFocus() }
        function move(d) { var it = items(); for (var i = 0; i < it.length; i++) if (it[i].activeFocus) { if (i + d >= 0 && i + d < it.length) { it[i + d].forceActiveFocus(); return true } else return false } return false }
        Keys.onDownPressed: (e) => { e.accepted = move(1) }
        Keys.onUpPressed: (e) => { e.accepted = move(-1) }

        Text { text: "Update the system"; color: Theme.textHi; font.pixelSize: 52; font.weight: Font.Bold }
        Text { text: "streamincOS · streaminc " + api.version; color: Theme.muted; font.pixelSize: 26 }
        Btn {
            objectName: "osUpdateNow"
            primary: !page.running
            text: page.running ? "Updating…" : "Check and install updates now"
            onClicked: page.start()
        }
        Btn {
            id: restartBtn
            objectName: "restartNow"
            visible: page.restartOffered
            primary: true
            text: "Restart the box now"
            onClicked: api.power("reboot")
        }
        Btn {
            visible: !!(page.appUpdate && page.appUpdate.available)
            text: page.appUpdating ? "Installing streaminc… it restarts by itself" : "Update streaminc to " + (page.appUpdate ? page.appUpdate.version : "")
            onClicked: if (!page.appUpdating) { page.appUpdating = true; app.handle(api.installUpdate(), function () {}, function (m) { page.appUpdating = false; app.toast(m) }) }
        }
        Text {
            objectName: "osUpdateMessage"
            width: 1600; wrapMode: Text.Wrap; font.pixelSize: 30
            color: page.st.state === "failed" ? Theme.gold : Theme.textBody
            text: page.messageText
        }
        Text {
            width: 1600; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 24
            text: "Updates the system's packages (Debian and Raspberry Pi OS: security fixes, drivers, the video player) with apt. You can keep watching meanwhile; it can take a few minutes. When an update needs a restart, the button above appears — nothing restarts by itself from here. Every night at 04:00 the box also updates itself and restarts only when an update needs it. Your bridge, media and settings are not touched."
        }
    }
}
