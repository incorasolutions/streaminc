"""TV remote keys Qt doesn't know. Over HDMI-CEC the kernel sends e.g. KEY_OK / KEY_SELECT for the OK button; Qt has
no key for them and delivers "unknown key" (the arrows work, OK does nothing). They're recognised here by their
Linux key code and turned into ordinary keys, whether or not the streaminc CEC keymap was loaded."""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt
from PySide6.QtGui import QKeyEvent

# Linux input key codes (linux/input-event-codes.h) → the key streaminc understands.
LINUX_KEYS = {
    352: Qt.Key_Return,      # KEY_OK (CEC "Select")
    353: Qt.Key_Return,      # KEY_SELECT
    96: Qt.Key_Return,       # KEY_KPENTER
    28: Qt.Key_Return,       # KEY_ENTER
    158: Qt.Key_Escape,      # KEY_BACK
    174: Qt.Key_Escape,      # KEY_EXIT
    1: Qt.Key_Escape,        # KEY_ESC
    402: Qt.Key_PageUp,      # KEY_CHANNELUP
    403: Qt.Key_PageDown,    # KEY_CHANNELDOWN
    358: Qt.Key_Menu,        # KEY_INFO
    139: Qt.Key_Menu,        # KEY_MENU
    127: Qt.Key_Menu,        # KEY_COMPOSE
    365: Qt.Key_Menu,        # KEY_EPG
    357: Qt.Key_Menu,        # KEY_OPTION
    141: Qt.Key_Menu,        # KEY_SETUP
    362: Qt.Key_Menu,        # KEY_PROGRAM
    164: Qt.Key_MediaTogglePlayPause,   # KEY_PLAYPAUSE
    200: Qt.Key_MediaTogglePlayPause,   # KEY_PLAYCD
    201: Qt.Key_MediaTogglePlayPause,   # KEY_PAUSECD
    207: Qt.Key_MediaTogglePlayPause,   # KEY_PLAY
    119: Qt.Key_MediaTogglePlayPause,   # KEY_PAUSE
    166: Qt.Key_MediaStop,   # KEY_STOPCD
    128: Qt.Key_MediaStop,   # KEY_STOP
    208: Qt.Key_AudioForward,   # KEY_FASTFORWARD
    168: Qt.Key_AudioRewind,    # KEY_REWIND
    163: Qt.Key_MediaNext,      # KEY_NEXTSONG
    165: Qt.Key_MediaPrevious,  # KEY_PREVIOUSSONG
    407: Qt.Key_MediaNext,      # KEY_NEXT
    412: Qt.Key_MediaPrevious,  # KEY_PREVIOUS
}
for _i, _code in enumerate((512, 513, 514, 515, 516, 517, 518, 519, 520, 521)):   # KEY_NUMERIC_0..9
    LINUX_KEYS[_code] = Qt.Key_0 + _i

_KNOWN = {Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right}


def translate(key: int, scan: int) -> int | None:
    """The key to use instead, or None to leave the event alone. Qt reports the Linux code as is (evdev input) or
    + 8 (libinput / xkb input), so both are tried."""
    if key not in (0, int(Qt.Key_unknown)) and key not in (int(Qt.Key_Select), int(Qt.Key_Back), int(Qt.Key_Exit),
                                                           int(Qt.Key_ChannelUp), int(Qt.Key_ChannelDown), int(Qt.Key_Info), int(Qt.Key_Guide)):
        return None
    for code in (scan - 8, scan):
        if code in LINUX_KEYS:
            return int(LINUX_KEYS[code])
    if key == int(Qt.Key_Select):
        return int(Qt.Key_Return)
    if key in (int(Qt.Key_Back), int(Qt.Key_Exit)):
        return int(Qt.Key_Escape)
    return None


class RemoteKeys(QObject):
    def eventFilter(self, obj, event):
        t = event.type()
        if t in (QEvent.KeyPress, QEvent.KeyRelease) and not getattr(event, "_streaminc", False):
            new = translate(int(event.key()), int(event.nativeScanCode()))
            if new is not None and new != int(event.key()):
                text = "\r" if new == int(Qt.Key_Return) else ("\x1b" if new == int(Qt.Key_Escape) else "")
                e = QKeyEvent(t, Qt.Key(new), event.modifiers(), event.nativeScanCode(), event.nativeVirtualKey(),
                              event.nativeModifiers(), text, event.isAutoRepeat(), event.count())
                QCoreApplication.sendEvent(obj, e)
                return True
        return False


def install(app) -> RemoteKeys:
    f = RemoteKeys(app)
    app.installEventFilter(f)
    return f
