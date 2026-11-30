import QtQuick

// First start: the bridge's address, then an invite code (also from outside: https://name:8788) or the bridge key.
FocusScope {
    id: page
    property bool useCode: true
    property string address: api.bridgeAddress
    property string secret: ""
    property string editing: ""      // "address" / "secret" while the keyboard is open
    property bool busy: false
    property string error: ""

    function submit() {
        if (!address.trim() || !secret.trim()) { error = useCode ? "Enter the bridge address and the invite code." : "Enter the bridge address and its key."; return }
        busy = true; error = ""
        app.handle(useCode ? api.join(address, secret) : api.pair(address, secret), function (h) {
            busy = false; app.connected(h)
        }, function (msg) { busy = false; error = msg })
    }
    function edit(which) { editing = which; kb.text = which === "address" ? address : secret; kb.forceActiveFocus() }

    Column {
        x: 140; y: 110; spacing: 28; width: 820
        Wordmark { size: 80 }
        Text { text: "Connect this box to your bridge"; color: Theme.textHi; font.pixelSize: 40; font.weight: Font.DemiBold }
        Text {
            width: parent.width; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 26
            text: "At home: the bridge's address (e.g. 192.168.1.10). Away from home: its secure address, e.g. https://myhome.example.com:8788, with an invite code from the owner."
        }
        BtnRow {
            id: mode; focus: true
            Btn { text: "Invite code"; small: true; primary: page.useCode; onClicked: page.useCode = true }
            Btn { text: "Bridge key"; small: true; primary: !page.useCode; onClicked: page.useCode = false }
            Keys.onDownPressed: addr.forceActiveFocus()
        }
        Field { id: addr; width: 820; label: "Bridge address"; value: page.address; onOpen: page.edit("address")
            Keys.onUpPressed: mode.focusFirst(); Keys.onDownPressed: sec.forceActiveFocus() }
        Field { id: sec; width: 820; label: page.useCode ? "Invite code" : "Bridge key (from its setup page)"; value: page.secret; secret: !page.useCode; onOpen: page.edit("secret")
            Keys.onUpPressed: addr.forceActiveFocus(); Keys.onDownPressed: go.forceActiveFocus() }
        Btn { id: go; text: page.busy ? "Connecting…" : "Connect"; primary: true; onClicked: if (!page.busy) page.submit()
            Keys.onUpPressed: sec.forceActiveFocus() }
        Text { visible: page.error !== ""; width: parent.width; wrapMode: Text.Wrap; text: page.error; color: Theme.softRed; font.pixelSize: 26 }
    }
    Rectangle {
        visible: page.editing !== ""
        x: 1920 - width - 48; y: 170; width: kb.width + 80; height: kb.height + 170; radius: 24; color: Theme.navy850
        Text { x: 40; y: 30; text: page.editing === "address" ? "Bridge address" : (page.useCode ? "Invite code" : "Bridge key"); color: Theme.muted; font.pixelSize: 24 }
        Text { x: 40; y: 66; width: kb.width; elide: Text.ElideLeft; text: kb.text + "▏"; color: Theme.textHi; font.pixelSize: 32 }
        Keyboard {
            id: kb; x: 40; y: 130
            onDone: {
                if (page.editing === "address") { page.address = text; page.editing = ""; sec.forceActiveFocus() }
                else { page.secret = text; page.editing = ""; go.forceActiveFocus() }
            }
            Keys.onPressed: (e) => { if (Theme.isBack(e.key) && e.key !== Qt.Key_Backspace) { kb.done(); e.accepted = true } }
        }
    }
}
