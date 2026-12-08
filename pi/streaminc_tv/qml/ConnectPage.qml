import QtQuick
import QtQuick.Controls

// Reaching the bridge (secure port at home, or the public address when away).
FocusScope {
    id: page
    property string error: ""
    property bool busy: true
    property bool trying: false
    property int tries: 0
    property bool done: false
    property bool paused: false          // "Change bridge" is open: no retries behind it
    // Right after the box starts, the network (and its clock) may need a little while: keep trying quietly for
    // the first 90 seconds, then show what's wrong, but go on trying (every 15 seconds; the bridge's Control): when the bridge answers,
    // streaminc opens by itself. Nothing is forgotten: the pairing stays as it is.
    readonly property int quietTries: 30
    function go() {
        if (trying || done || paused) return
        trying = true
        if (tries < quietTries) { busy = true }
        app.handle(api.connectBridge(), function (h) {
            trying = false; done = true; retry.stop()
            if (h.secureError) app.toast(h.secureError)
            app.connected(h)
        }, function (msg) {
            trying = false; tries++
            error = msg
            if (tries >= quietTries && busy) { busy = false; buttons.focusFirst() }
            retry.interval = tries < quietTries ? 3000 : api.retrySeconds * 1000
            retry.restart()
        })
    }
    Timer { id: retry; repeat: false; onTriggered: page.go() }
    Component.onCompleted: go()
    StackView.onActivated: if (paused) { paused = false; go() }
    // The same logo, size and place as the boot logo (Plymouth), so the box goes from one to the other smoothly.
    Wordmark { size: 152; anchors.centerIn: parent }
    Column {
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.verticalCenter; topMargin: 140 }
        spacing: 36
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.busy ? (page.tries > 0 ? "Connecting to your bridge…" : "") : "Can't reach your bridge"
            color: Theme.textBody; font.pixelSize: 34
        }
        Text {
            width: 1300; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            anchors.horizontalCenter: parent.horizontalCenter
            visible: page.error !== "" && !page.busy
            text: page.error + "\n" + api.bridgeAddress + "\nTrying again by itself every " + api.retrySeconds + " seconds…"; color: Theme.softRed; font.pixelSize: 26
        }
        BtnRow {
            id: buttons; visible: !page.busy; focus: true
            anchors.horizontalCenter: parent.horizontalCenter
            Btn { text: "Try again"; primary: true; onClicked: { retry.stop(); page.go() } }
            Btn { text: "Change bridge"; onClicked: { retry.stop(); page.paused = true; app.push("SetupPage.qml") } }
        }
    }
}
