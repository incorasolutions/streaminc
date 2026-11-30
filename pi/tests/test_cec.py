"""The TV switched to another input and back: streaminc answers like a real player, so the remote keeps working."""
import importlib.machinery
import importlib.util
import os

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = importlib.machinery.SourceFileLoader("cec_follower", os.path.join(PI, "debian", "cec-follower"))
spec = importlib.util.spec_from_loader("cec_follower", loader)
cec = importlib.util.module_from_spec(spec)
loader.exec_module(cec)

# what "cec-ctl --monitor" prints (v4l-utils)
MONITOR = """\
Event: State Change: PA: 1.0.0.0, LA mask: 0x0010, Conn Info: no
	Timestamp: 10.000s

Received from TV to all (0 to 15): ROUTING_CHANGE (0x80):
	orig-phys-addr: 1.0.0.0
	new-phys-addr: 0.0.0.0
	Sequence: 3 Rx Timestamp: 20.000s

Received from TV to all (0 to 15): REQUEST_ACTIVE_SOURCE (0x85)
	Sequence: 4 Rx Timestamp: 21.000s

Received from TV to all (0 to 15): SET_STREAM_PATH (0x86):
	phys-addr: 1.0.0.0
	Sequence: 5 Rx Timestamp: 30.000s

Received from TV to Playback Device 1 (0 to 4): MENU_REQUEST (0x8d):
	menu-req: query (0x02)

Received from TV to Playback Device 1 (0 to 4): GIVE_DEVICE_POWER_STATUS (0x8f)

Received from TV to all (0 to 15): REQUEST_ACTIVE_SOURCE (0x85)
"""


def test_switching_inputs_back_and_forth():
    f = cec.Follower(None)
    sent = []
    for item in cec.parse(MONITOR.splitlines()):
        if item[0] == "PA":
            f.pa = item[1]
            continue
        sent.append((item[2], f.handle(*item)))
    assert f.pa == "1.0.0.0"
    assert sent == [
        ("ROUTING_CHANGE", []),                                        # the TV went to its tuner: quiet
        ("REQUEST_ACTIVE_SOURCE", []),                                 # not ours to claim now
        ("SET_STREAM_PATH", [["--to", "15", "--active-source", "phys-addr=1.0.0.0"]]),   # back to the Pi
        ("MENU_REQUEST", [["--to", "0", "--menu-status", "menu-state=0"]]),
        ("GIVE_DEVICE_POWER_STATUS", [["--to", "0", "--report-power-status", "pwr-state=0"]]),
        ("REQUEST_ACTIVE_SOURCE", [["--to", "15", "--active-source", "phys-addr=1.0.0.0"]]),
    ]


def test_routing_to_our_port_and_another_player_taking_over():
    f = cec.Follower("2.0.0.0")
    assert f.handle(0, 15, "ROUTING_CHANGE", {"orig-phys-addr": "1.0.0.0", "new-phys-addr": "2.0.0.0"})[0][2] == "--active-source"
    assert f.handle(8, 15, "ACTIVE_SOURCE", {"phys-addr": "3.0.0.0"}) == [] and not f.active
    assert f.handle(0, 15, "REQUEST_ACTIVE_SOURCE", {}) == []
    assert cec.Follower("f.f.f.f").announce() == []                   # no address (TV off): say nothing
