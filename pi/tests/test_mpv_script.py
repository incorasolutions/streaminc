"""streaminc.lua run in a real Lua 5.1 (mpv's dialect) against a fake mpv: skip intro / recap and Up next."""
import json
import os

import pytest

lupa = pytest.importorskip("lupa.lua51")

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "streaminc_tv", "mpv", "streaminc.lua")

PRELUDE = r"""
local py = ...
local function any() return setmetatable({}, {__index = function() return function() end end}) end
local mp = setmetatable({}, {__index = function() return function() end end})
mp.create_osd_overlay = function()
    local o = {data = "", res_x = 0, res_y = 0}
    function o:update() end
    function o:remove() end
    return o
end
mp.get_opt = function(k) return py.opt(k) end
mp.observe_property = function(name, kind, fn) py.observe(name, fn) end
mp.set_property_bool = function(k, v) py.setp(k, v) end
mp.get_time = function() return py.clock() end
mp.get_property_number = function(k, d) local v = py.prop(k); if v == nil then return d end; return v end
mp.get_property_bool = function(k, d) local v = py.prop(k); if v == nil then return d end; return v end
mp.get_property = function(k, d) return d end
mp.get_property_native = function(k, d) return d end
mp.commandv = function(...) py.cmd(table.concat({...}, " ")) end
mp.command = function(c) py.cmd(c) end
mp.osd_message = function(m) py.note(m or "") end
mp.add_periodic_timer = function(iv, fn) py.timer(iv, fn); return any() end
mp.add_timeout = function(d, fn)
    local t = {d = d, fn = fn, dead = false}
    function t:kill() self.dead = true end
    function t:is_enabled() return not self.dead end
    py.timeout(t)
    return t
end
mp.add_forced_key_binding = function(key, name, fn) py.bind(name, fn) end
mp.add_key_binding = function(key, name, fn) py.key(name, fn) end
mp.remove_key_binding = function(name) py.unbind(name) end
mp.register_script_message = function(name, fn) py.message(name, fn) end
local utils = {parse_json = function(s) return py.parse(s) end, format_json = function() return "{}" end}
local assdraw = {ass_new = function()
    local a = {text = ""}
    return setmetatable(a, {__index = function() return function() end end})
end}
package.preload["mp"] = function() return mp end
package.preload["mp.utils"] = function() return utils end
package.preload["mp.assdraw"] = function() return assdraw end
"""


class FakeMpv:
    def __init__(self, opts=None):
        self.opts, self.observed = opts or {}, {}
        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.now, self.props, self.cmds, self.notes = 0.0, {"pause": False}, [], []
        self.bindings, self.messages, self.timers, self.timeouts, self.keys = {}, {}, [], [], {}
        lua = self.lua

        def to_lua(v):
            if isinstance(v, dict):
                return lua.table_from({k: to_lua(x) for k, x in v.items()})
            if isinstance(v, list):
                return lua.table_from([to_lua(x) for x in v])
            return v

        py = {
            "clock": lambda: self.now, "prop": lambda k: self.props.get(k),
            "cmd": self.cmds.append, "note": self.notes.append,
            "timer": lambda iv, fn: self.timers.append((iv, fn)),
            "timeout": self.timeouts.append,
            "opt": lambda k: self.opts.get(k),
            "observe": lambda name, fn: self.observed.__setitem__(name, fn),
            "setp": lambda k, v: self.props.__setitem__(k, v),
            "key": lambda name, fn: self.keys.__setitem__(name, fn),
            "bind": lambda name, fn: self.bindings.__setitem__(name, fn),
            "unbind": lambda name: self.bindings.pop(name, None),
            "message": lambda name, fn: self.messages.__setitem__(name, fn),
            "parse": lambda s: to_lua(json.loads(s)),
        }
        with open(SCRIPT, encoding="utf-8") as f:
            source = f.read()
        lua.globals()["__py"] = lua.table_from(py)
        lua.execute("local py = __py\n" + PRELUDE.split("local py = ...", 1)[1])
        lua.execute(source)
        self.tick_fn = [fn for iv, fn in self.timers if iv == 0.25][-1]

    def segments(self, **segs):
        self.messages["streaminc-segments"](json.dumps(segs))

    def tick(self, pos, n=1, dur=130.0):
        self.props.update({"time-pos": pos, "duration": dur})
        for _ in range(n):
            self.tick_fn()
            self.now += 0.25

    def press(self, key):
        fn = self.bindings[f"streaminc-x-{key}"]
        fn()

    def remote(self, name, n=1):
        """A key as mpv delivers it to the script's own bindings (the bar, the menus)."""
        for _ in range(n):
            self.bindings[name](self.lua.table_from({"event": "press"}))
            self.now += 1

    def fire_timeouts(self):
        for t in [t for t in self.timeouts if not t.dead]:
            t.dead = True
            t.fn()


def test_intro_skipped_by_itself_once():
    m = FakeMpv()
    m.segments(ranges=[{"s": 10, "e": 40, "label": "intro"}], mode="auto")
    m.tick(5)
    assert not m.cmds
    m.tick(12)
    assert m.cmds == ["seek 40 absolute"] and m.notes[-1] == "Intro skipped"
    m.tick(15)                   # you went back into the intro on purpose: it plays
    assert m.cmds == ["seek 40 absolute"]


def test_skip_button_with_ok():
    m = FakeMpv()
    m.segments(ranges=[{"s": 0, "e": 20, "label": "recap"}, {"s": 30, "e": 60, "label": "intro"}], mode="button")
    m.tick(2)
    assert "streaminc-x-ENTER" in m.bindings and not m.cmds
    m.press("ENTER")
    assert m.cmds == ["seek 20 absolute"] and m.notes[-1] == "Recap skipped"
    assert "streaminc-x-ENTER" not in m.bindings       # OK is the player's own again
    m.tick(31)
    assert "streaminc-x-ENTER" in m.bindings
    m.tick(31, n=45)                                    # nobody pressed it: it goes away after 10 s
    assert "streaminc-x-ENTER" not in m.bindings and m.cmds == ["seek 20 absolute"]


def test_off_does_nothing():
    m = FakeMpv()
    m.segments(ranges=[{"s": 10, "e": 40, "label": "intro"}], mode="off")
    m.tick(12)
    assert not m.cmds and not m.bindings


def test_up_next_counts_down_at_the_credits():
    m = FakeMpv()
    m.segments(ranges=[], mode="auto", credits=100, next="S1E2 · Next one", autonext=True)
    m.tick(90)
    assert not m.bindings
    m.tick(101, n=20)                                   # 5 s in
    assert "streaminc-x-ENTER" in m.bindings and not m.cmds
    m.tick(106, n=21)                                   # 10 s: the next episode
    assert m.cmds == ["script-message streaminc next"]


def test_up_next_ok_and_back():
    m = FakeMpv()
    m.segments(ranges=[], mode="auto", credits=100, next="S1E2", autonext=True)
    m.tick(101)
    m.press("ENTER")
    assert m.cmds == ["script-message streaminc next"]

    m = FakeMpv()
    m.segments(ranges=[], mode="auto", credits=100, next="S1E2", autonext=True)
    m.tick(101)
    m.press("BS")                                       # keep watching the credits
    m.tick(102, n=60)
    assert not m.cmds and "streaminc-x-ENTER" not in m.bindings


def test_no_next_episode_no_card():
    m = FakeMpv()
    m.segments(ranges=[], mode="auto", credits=100, autonext=True)
    m.tick(110, n=60)
    assert not m.cmds and not m.bindings


def sleep_menu(m, steps):
    """OK (the bar), → to ⚙, OK, ↓ to Sleep timer, OK, ↓ `steps` times, OK."""
    m.keys["ok"]()
    m.remote("streaminc-osd-RIGHT", 4)
    m.remote("streaminc-osd-ENTER")
    m.remote("streaminc-menu-DOWN", 5)
    m.remote("streaminc-menu-ENTER")
    m.remote("streaminc-menu-DOWN", steps)
    m.remote("streaminc-menu-ENTER")


def test_sleep_timer_minutes():
    m = FakeMpv()
    m.props.update({"time-pos": 10, "duration": 3000})
    sleep_menu(m, 2)                                    # 30 minutes
    assert m.cmds == ["script-message streaminc sleep off"] and m.notes[-1] == "Sleep timer: 30 minutes"
    assert sorted(t.d for t in m.timeouts if not t.dead and t.d >= 60) == [29 * 60, 30 * 60]
    m.fire_timeouts()
    assert m.cmds[-1] == "script-message streaminc sleep now" and any("1 minute" in n for n in m.notes)


def test_sleep_timer_end_and_off():
    m = FakeMpv()
    m.props.update({"time-pos": 10, "duration": 3000})
    sleep_menu(m, 6)                                    # at the end of this one
    assert m.cmds == ["script-message streaminc sleep end"]
    m.segments(ranges=[], mode="auto", credits=100, next="S1E2", autonext=True)
    m.tick(101, n=60)                                   # no Up next: the box stops at the end
    assert m.cmds == ["script-message streaminc sleep end"] and "streaminc-x-ENTER" not in m.bindings
    m.remote("streaminc-osd-ENTER")                     # the bar is still on ⚙: Settings → Sleep timer → ↓ (wraps to Off)
    m.remote("streaminc-menu-DOWN", 5)
    m.remote("streaminc-menu-ENTER")
    m.remote("streaminc-menu-DOWN")
    m.remote("streaminc-menu-ENTER")
    assert m.cmds[-1] == "script-message streaminc sleep off" and m.notes[-1] == "Sleep timer: Off"



def test_waits_for_the_tv_refresh_rate():
    """Refresh rate matching on: once the frame rate is known mpv pauses, asks streaminc, and plays on its answer."""
    m = FakeMpv({"streaminc-rate": "yes"})
    m.observed["container-fps"](None, 23.976)
    assert m.props["pause"] is True and m.cmds == ["script-message streaminc rate 23.9760"]
    m.observed["container-fps"](None, 23.976)                   # once per file
    assert len(m.cmds) == 1
    m.messages["streaminc-rate-done"]()
    assert m.props["pause"] is False
    m = FakeMpv({"streaminc-rate": "yes"})                      # streaminc never answers: plays on after 8 s
    m.observed["container-fps"](None, 25.0)
    m.fire_timeouts()
    assert m.props["pause"] is False
    assert "container-fps" not in FakeMpv().observed            # off: nothing asked
