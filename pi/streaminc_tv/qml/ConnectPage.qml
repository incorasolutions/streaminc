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
    // The same logo, size and place as the boot logo (Plymouth), so the box goes from one to the other smoothly.
    Wordmark { size: 152; anchors.centerIn: parent }
    Column {
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.verticalCenter; topMargin: 140 }
        spacing: 36
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.busy ? "" : "Can't reach your bridge"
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
