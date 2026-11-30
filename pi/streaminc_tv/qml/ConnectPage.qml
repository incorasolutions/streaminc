import QtQuick

// Reaching the bridge (secure port at home, or the public address when away).
FocusScope {
    id: page
    property string error: ""
    property bool busy: true
    function go() {
        busy = true; error = ""
        app.handle(api.connectBridge(), function (h) {
            if (h.secureError) app.toast(h.secureError)
            app.connected(h)
        }, function (msg) { busy = false; error = msg; buttons.focusFirst() })
    }
    Component.onCompleted: go()
    Column {
        anchors.centerIn: parent; spacing: 36
        Wordmark { size: 96; anchors.horizontalCenter: parent.horizontalCenter }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.busy ? "Connecting to your bridge…" : "Can't reach your bridge"
            color: Theme.textBody; font.pixelSize: 34
        }
        Text {
            visible: page.error !== ""; width: 1300; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.error + "\n" + api.bridgeAddress; color: Theme.softRed; font.pixelSize: 26
        }
        BtnRow {
            id: buttons; visible: !page.busy; focus: true
            anchors.horizontalCenter: parent.horizontalCenter
            Btn { text: "Try again"; primary: true; onClicked: page.go() }
            Btn { text: "Change bridge"; onClicked: app.push("SetupPage.qml") }
        }
    }
}
