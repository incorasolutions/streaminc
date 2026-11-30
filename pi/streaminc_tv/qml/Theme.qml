pragma Singleton
import QtQuick

// The same colours as the TV, phone, tablet and PC apps.
QtObject {
    readonly property color navy950: "#060C1C"
    readonly property color navy900: "#0A1530"
    readonly property color navy850: "#0E1B3C"
    readonly property color navy800: "#13234B"
    readonly property color navy700: "#1B2F5F"
    readonly property color navy600: "#26407A"
    readonly property color accent: "#8DB4FF"
    readonly property color accentDeep: "#5A86E6"
    readonly property color gold: "#F2C879"
    readonly property color softRed: "#FF9C9C"
    readonly property color textHi: "#E9EEF9"
    readonly property color textBody: "#C6D0E6"
    readonly property color muted: "#8E9CC0"
    readonly property var profileColors: ["#5A86E6", "#E6735A", "#5AC08C", "#E6B85A", "#B45AE6", "#5AC8E6", "#E65A9B", "#8C8C8C"]
    // TVs cut the edges (overscan): everything stays inside this margin.
    readonly property int edge: 72

    // The remote: HDMI-CEC (kernel keymap), a USB/Bluetooth remote or a keyboard.
    function isOk(k) { return k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Select || k === Qt.Key_Space }
    function isBack(k) { return k === Qt.Key_Escape || k === Qt.Key_Back || k === Qt.Key_Exit || k === Qt.Key_Backspace || k === Qt.Key_Close }
    function isMenu(k) { return k === Qt.Key_Menu || k === Qt.Key_Info || k === Qt.Key_I || k === Qt.Key_M || k === Qt.Key_Guide }

    function time(sec) {
        sec = Math.max(0, Math.floor(sec || 0))
        var h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60
        return (h > 0 ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (s < 10 ? "0" : "") + s
    }
    function clock(unix) {
        var d = new Date(unix * 1000)
        return (d.getHours() < 10 ? "0" : "") + d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes()
    }
    function pct(x) { return Math.round((x || 0) * 100) + "%" }
}
