-- streaminc inside mpv: the player's bar and menus, made for a TV remote (no mouse).
--
-- Movies and episodes: OK or any arrow shows the bar (year, title, progress, time, ↺10 ▶ ↻10 · CC Audio ⚙ ·
-- Info Chapters), with the focus on ▶. In the bar ←/→ move, OK presses, ↑/↓ switch rows: the progress bar (top:
-- ←/→ move the knob, it jumps there when you stop or on OK), the controls, Info/Chapters. Back hides it.
-- Menus: ↑/↓ move, OK choose, Back close.
-- Live TV keeps a simple bar (channel, OK = channel list, ← audio, → subtitles).
local mp = require "mp"
local assdraw = require "mp.assdraw"
local utils = require "mp.utils"

-- A held key steps calmly: one step on press, then (held over 0.6 s) at most 5 steps a second. Over HDMI-CEC the
-- TV's "released" can come late, and an unthrottled repeat runs through a whole menu in a blink.
local function steady(fn)
    local down_at, last = 0, 0
    return function(e)
        local now = mp.get_time()
        if e.event == "down" or e.event == "press" then
            down_at, last = now, now
            fn()
        elseif e.event == "repeat" and now - down_at >= 0.6 and now - last >= 0.2 then
            last = now
            fn()
        end
    end
end

local info = mp.create_osd_overlay("ass-events")
local menu = mp.create_osd_overlay("ass-events")
local hide_timer = nil
local menu_state = nil          -- {title=, items={{label=, action=fn, current=bool}}, pos=}
local live = mp.get_opt("streaminc-live") == "yes"

-- what streaminc knows about the title (year, overview), in a small JSON file
local meta = {}
do
    local path = mp.get_opt("streaminc-info")
    if path and path ~= "" then
        local f = io.open(path, "r")
        if f then meta = utils.parse_json(f:read("*a")) or {}; f:close() end
    end
end

-- the player's own preferences (subtitle background and size), kept on the box for every video
local prefs_path = mp.get_opt("streaminc-prefs")
local prefs = {}
if prefs_path and prefs_path ~= "" then
    local f = io.open(prefs_path, "r")
    if f then prefs = utils.parse_json(f:read("*a")) or {}; f:close() end
end
local function save_prefs()
    if not prefs_path or prefs_path == "" then return end
    local json = utils.format_json(prefs)       -- (format_json also returns an error value: only the text is written)
    local f = io.open(prefs_path, "w")
    if f and json then f:write(json); f:close() end
end

local SUB_BACKS = {
    {"Outline", "outline"}, {"Shadow", "shadow"}, {"Dark box", "dark"}, {"Black box", "black"},
}
local SUB_SIZES = {{"Small", 44}, {"Medium", 55}, {"Large", 66}, {"Huge", 80}}

local function apply_sub_style()
    local back = prefs.subBack or "outline"
    -- (older mpv without sub-border-style: the box is skipped, the rest still applies)
    if back == "dark" or back == "black" then
        mp.set_property("sub-border-style", "background-box")
        mp.set_property("sub-back-color", back == "dark" and "#A0000000" or "#FF000000")
        mp.set_property("sub-ass-override", "force")      -- the box for styled (ASS) subtitles too
    else
        mp.set_property("sub-border-style", "outline-and-shadow")
        mp.set_property("sub-ass-override", "yes")
        mp.set_property_number("sub-border-size", back == "shadow" and 1.5 or 3)
        mp.set_property_number("sub-shadow-offset", back == "shadow" and 2.5 or 0)
    end
    mp.set_property_number("sub-font-size", tonumber(prefs.subSize) or 55)
end
apply_sub_style()

local function label_of(list, value)
    for _, v in ipairs(list) do if v[2] == value then return v[1] end end
    return list[1][1]
end

local osd = {open = false, row = "controls", pos = 2, panel = nil}
-- v2.0 switches from the setup page (Control): the features turned off (streaminc sends them when a film starts)
local off = {}
local function on(k) return not off[k] end
mp.register_script_message("streaminc-flags", function(json)
    off = {}
    for _, k in ipairs(utils.parse_json(json or "[]") or {}) do off[k] = true end
end)
local function chapter_name()
    local c = mp.get_property_number("chapter", -1)
    local list = mp.get_property_native("chapter-list", {}) or {}
    local t = (c >= 0 and list[c + 1]) and list[c + 1].title or ""
    if t == "" or t:match("^[Cc]hapter %d+$") or t:match("^%d+$") then return "" end
    return t
end   -- panel: "info" while the overview shows
local CONTROLS = {"back10", "play", "fwd10", "cc", "audio", "gear"}

local function fmt(t)
    if not t or t < 0 then return "0:00" end
    t = math.floor(t)
    local h, m, s = math.floor(t / 3600), math.floor(t % 3600 / 60), t % 60
    if h > 0 then return string.format("%d:%02d:%02d", h, m, s) end
    return string.format("%d:%02d", m, s)
end

local function esc(s)
    return (tostring(s or ""):gsub("\\", "\\\\"):gsub("{", "\\{"):gsub("}", "\\}"):gsub("\n", " "))
end

local function screen()
    local w, h = mp.get_osd_size()
    if not w or w == 0 then w, h = 1920, 1080 end
    return w, h
end

local function tabs()
    local t = {"info"}
    if #(mp.get_property_native("chapter-list", {}) or {}) > 0 then table.insert(t, "chapters") end
    return t
end

local function wrap(text, width)
    local lines, line = {}, ""
    for word in tostring(text or ""):gmatch("%S+") do
        if #line + #word + 1 > width then table.insert(lines, line); line = word
        else line = (line == "" and word) or (line .. " " .. word) end
    end
    if line ~= "" then table.insert(lines, line) end
    return lines
end

-- one piece of text: x, y, alignment (7 top-left, 1 bottom-left, 3 bottom-right, 5 centre), size, colour (BGR)
local function text(a, s, x, y, an, size, col, str, bold)
    a:new_event(); a:pos(x, y); a:an(an)
    a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&H%s&%s}", math.floor(size * s), col, bold and "\\b1" or ""))
    a:append(str)
end

local function box(a, x0, y0, x1, y1, col, alpha, r)
    a:new_event(); a:pos(0, 0)
    a:append(string.format("{\\bord0\\shad0\\1c&H%s&\\1a&H%s&}", col, alpha or "00"))
    a:draw_start()
    if r then a:round_rect_cw(x0, y0, x1, y1, r) else a:rect_cw(x0, y0, x1, y1) end
    a:draw_stop()
end

local WHITE, SOFT, MUTED, DARK = "FFFFFF", "E6E6E6", "A0A0A0", "101010"

-- the sleep timer: minutes on the clock, or the end of this episode / film; then the box stops (and turns the TV off)
local sleep = {mode = "off"}
local function sleep_label()
    if sleep.mode == "end" then return "end of this one" end
    if sleep.mode == "min" then return "in " .. math.max(1, math.ceil((sleep.at - mp.get_time()) / 60)) .. " min" end
    return "Off"
end

local function draw_movie(a, w, h, s)
    local pos = mp.get_property_number("time-pos", 0)
    local dur = mp.get_property_number("duration", 0)
    local paused = mp.get_property_bool("pause", false)
    local speed = mp.get_property_number("speed", 1)
    local L, R = 56 * s, w - 56 * s
    -- shade the bottom of the picture (two steps, like a gradient)
    box(a, 0, h - 360 * s, w, h - 250 * s, "000000", "A0")
    box(a, 0, h - 250 * s, w, h, "000000", "50")
    if osd.panel == "info" and meta.overview and meta.overview ~= "" then
        local lines = wrap(meta.overview, 95)
        local top = h - 300 * s - (#lines * 36 + 40) * s
        box(a, L - 20 * s, top - 20 * s, math.min(R, L + 1500 * s), h - 290 * s, "000000", "40", 16 * s)
        for i, l in ipairs(lines) do text(a, s, L, top + (i - 1) * 36 * s, 7, 28, SOFT, esc(l)) end
    end
    if meta.year and meta.year ~= "" then text(a, s, L, h - 290 * s, 1, 24, MUTED, esc(meta.year)) end
    text(a, s, L, h - 238 * s, 1, 46, WHITE, esc(mp.get_property("media-title", "")), true)
    -- the progress line with its knob
    local y = h - 205 * s
    local on_bar = osd.open and osd.row == "progress"
    local at = osd.scrub or pos                       -- where the knob points (while scrubbing: where it will jump)
    local thick = on_bar and 4 or 2
    box(a, L, y - thick * s, R, y + thick * s, "808080", "40")
    local frac = (dur > 0) and math.min(1, at / dur) or 0
    local kx = L + (R - L) * frac
    box(a, L, y - (thick + 1) * s, kx, y + (thick + 1) * s, WHITE)
    local k = on_bar and 18 or 11
    box(a, kx - k * s, y - k * s, kx + k * s, y + k * s, WHITE, "00", k * s)
    if on_bar then                                    -- the time it points at, above the knob
        local bx = math.max(L + 70 * s, math.min(R - 70 * s, kx))
        box(a, bx - 70 * s, y - 72 * s, bx + 70 * s, y - 30 * s, WHITE, "00", 12 * s)
        text(a, s, bx, y - 51 * s, 5, 28, DARK, fmt(at), true)
    end
    local cn = on("pchapn") and chapter_name() or ""
    text(a, s, L, h - 160 * s, 1, 26, SOFT, fmt(pos) .. (cn ~= "" and ("   ·   " .. esc(cn)) or ""))
    if sleep.mode ~= "off" then text(a, s, (L + R) / 2, h - 160 * s, 2, 26, SOFT, "☾ " .. sleep_label()) end
    local left = (dur > pos) and (dur - pos) / speed or 0
    text(a, s, R, h - 160 * s, 3, 26, SOFT, "−" .. fmt(left) .. "  /  " .. os.date("%H:%M", os.time() + math.floor(left)))
    -- the controls
    local labels = {back10 = "↺10", play = paused and "▶" or "❚❚", fwd10 = "↻10", cc = "CC", audio = "Audio", gear = "⚙"}
    local xs = {back10 = L + 32 * s, play = L + 130 * s, fwd10 = L + 228 * s,
                cc = R - 250 * s, audio = R - 130 * s, gear = R - 24 * s}
    local cy = h - 98 * s
    for i, key in ipairs(CONTROLS) do
        local focused = osd.open and osd.row == "controls" and osd.pos == i
        local size = (key == "play") and 40 or 30
        if focused then
            local half = (key == "audio") and 62 or 42
            box(a, xs[key] - half * s, cy - 30 * s, xs[key] + half * s, cy + 30 * s, WHITE, "00", 30 * s)
        end
        text(a, s, xs[key], cy, 5, size, focused and DARK or WHITE, labels[key], key == "play")
    end
    -- Info / Chapters
    local tx = L
    for i, t in ipairs(tabs()) do
        local label = (t == "info") and "Info" or "Chapters"
        local focused = osd.open and osd.row == "tabs" and osd.pos == i
        if focused then box(a, tx - 14 * s, h - 62 * s, tx + (#label * 15 + 14) * s, h - 18 * s, WHITE, "00", 22 * s) end
        text(a, s, tx, h - 40 * s, 4, 26, focused and DARK or SOFT, label, true)
        tx = tx + (#label * 15 + 50) * s
    end
end

local function draw_live(a, w, h, s)
    local paused = mp.get_property_bool("pause", false)
    box(a, 0, h - 200 * s, w, h, "000000", "50")
    text(a, s, 56 * s, h - 120 * s, 1, 44, WHITE, esc(mp.get_property("media-title", "")), true)
    text(a, s, 56 * s, h - 60 * s, 1, 26, MUTED,
         (paused and "❚❚  paused    " or "") .. "OK channels   ← audio   → subtitles   Menu picture")
end

local function draw_info()
    local w, h = screen()
    local s = h / 1080
    local a = assdraw.ass_new()
    if live then draw_live(a, w, h, s) else draw_movie(a, w, h, s) end
    info.res_x, info.res_y, info.data = w, h, a.text
    info:update()
end

local function keep_up()
    return mp.get_property_bool("pause", false) or menu_state or osd.panel
end

local close_osd   -- below

local function hide_info()
    if keep_up() then return end
    if osd.open then close_osd() end
    info:remove()
end

local function show_info(seconds)
    draw_info()
    if hide_timer then hide_timer:kill() end
    hide_timer = mp.add_timeout(seconds or 5, hide_info)
end

mp.add_periodic_timer(0.5, function()
    if info.data ~= "" and (keep_up() or (hide_timer and hide_timer:is_enabled())) then draw_info() end
end)
mp.observe_property("pause", "bool", function(_, p)
    if p then draw_info() elseif info.data ~= "" then show_info(5) end
end)

local MAX_ROWS = 10
local function short(label, n)
    label = tostring(label or "")
    if #label > n then return label:sub(1, n - 1) .. "…" end
    return label
end

local function draw_menu()
    if not menu_state then menu:remove(); return end
    local w, h = screen()
    local s = h / 1080
    local a = assdraw.ass_new()
    local n = #menu_state.items
    local rows = math.min(n, MAX_ROWS)
    -- the window of rows that is shown: the chosen row stays in view
    local first = math.max(1, math.min(menu_state.pos - math.floor(rows / 2), n - rows + 1))
    local bw = math.min(900 * s, w - 144 * s)
    local x, y = w - bw - 72 * s, 80 * s
    local bh = (130 + rows * 66) * s
    a:new_event(); a:pos(0, 0); a:append("{\\bord0\\shad0\\1c&H301508&\\1a&H10&}")
    a:draw_start(); a:round_rect_cw(x, y, x + bw, y + bh, 24 * s); a:draw_stop()
    a:new_event(); a:pos(x + 36 * s, y + 28 * s); a:an(7)
    a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HC09C8E&}", math.floor(30 * s)))
    a:append(esc(menu_state.title) .. (n > rows and string.format("   %d/%d", menu_state.pos, n) or ""))
    for i = first, first + rows - 1 do
        local it = menu_state.items[i]
        local ry = y + (80 + (i - first) * 66) * s
        if i == menu_state.pos then
            a:new_event(); a:pos(0, 0); a:append("{\\bord0\\shad0\\1c&HF9EEE9&}")
            a:draw_start(); a:round_rect_cw(x + 20 * s, ry, x + bw - 20 * s, ry + 58 * s, 14 * s); a:draw_stop()
        end
        a:new_event(); a:pos(x + 44 * s, ry + 29 * s); a:an(4)
        local col = (i == menu_state.pos) and "&H1C0C06&" or "&HF9EEE9&"
        a:append(string.format("{\\fs%d\\bord0\\shad0\\q2\\1c%s}", math.floor(28 * s), col))
        a:append((it.current and "✓  " or "     ") .. esc(short(it.label, 52)))
    end
    if first > 1 then
        a:new_event(); a:pos(x + bw - 50 * s, y + 30 * s); a:an(7)
        a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HC09C8E&}▲", math.floor(28 * s)))
    end
    if first + rows - 1 < n then
        a:new_event(); a:pos(x + bw - 50 * s, y + bh - 48 * s); a:an(7)
        a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HC09C8E&}▼", math.floor(28 * s)))
    end
    menu.res_x, menu.res_y, menu.data = w, h, a.text
    menu:update()
end

local menu_keys = {"UP", "DOWN", "ENTER", "KP_ENTER", "SPACE", "ESC", "BS", "LEFT", "RIGHT", "MENU", "CLOSE_WIN"}

local osd_bind, osd_unbind   -- the bar's keys (below): off while a menu is open, back after

local function close_menu()
    menu_state = nil
    menu:remove()
    for _, k in ipairs(menu_keys) do mp.remove_key_binding("streaminc-menu-" .. k) end
    if osd.open then osd_bind() end
    show_info(4)
end

local function open_menu(title, items)
    if menu_state then
        for _, k in ipairs(menu_keys) do mp.remove_key_binding("streaminc-menu-" .. k) end
    end
    if osd.open then osd_unbind() end
    local pos = 1
    for i, it in ipairs(items) do if it.current then pos = i end end
    menu_state = {title = title, items = items, pos = pos}
    local function move(d)
        menu_state.pos = ((menu_state.pos - 1 + d) % #menu_state.items) + 1
        draw_menu()
    end
    local function choose()
        local it = menu_state.items[menu_state.pos]
        close_menu()
        if it and it.action then it.action() end
    end
    mp.add_forced_key_binding("UP", "streaminc-menu-UP", steady(function() move(-1) end), {repeatable = true, complex = true})
    mp.add_forced_key_binding("DOWN", "streaminc-menu-DOWN", steady(function() move(1) end), {repeatable = true, complex = true})
    for _, k in ipairs({"ENTER", "KP_ENTER", "SPACE", "RIGHT"}) do mp.add_forced_key_binding(k, "streaminc-menu-" .. k, choose) end
    for _, k in ipairs({"ESC", "BS", "LEFT", "MENU", "CLOSE_WIN"}) do mp.add_forced_key_binding(k, "streaminc-menu-" .. k, close_menu) end
    draw_info()
    draw_menu()
end

local function track_label(t)
    local parts = {}
    if t.lang then table.insert(parts, string.upper(t.lang)) end
    if t.title then table.insert(parts, t.title) end
    if t.codec then table.insert(parts, string.upper(t.codec)) end
    if t["demux-channel-count"] then table.insert(parts, t["demux-channel-count"] .. " ch") end
    if t.external then table.insert(parts, "downloaded") end
    if #parts == 0 then return "Track " .. t.id end
    return table.concat(parts, " · ")
end

local function tracks(kind)
    local out = {}
    for _, t in ipairs(mp.get_property_native("track-list", {})) do
        if t.type == kind then table.insert(out, t) end
    end
    return out
end

local function audio_menu()
    local items = {}
    for _, t in ipairs(tracks("audio")) do
        table.insert(items, {label = track_label(t), current = t.selected, action = function()
            mp.set_property_number("aid", t.id)
            mp.osd_message("Audio: " .. track_label(t), 2)
        end})
    end
    if #items == 0 then mp.osd_message("No audio tracks", 2); return end
    open_menu("Audio", items)
end

local function subs_menu()
    local any = false
    local items = {{label = "Off", current = false, action = function()
        mp.set_property("sid", "no"); mp.osd_message("Subtitles off", 2) end}}
    for _, t in ipairs(tracks("sub")) do
        if t.selected then any = true end
        table.insert(items, {label = track_label(t), current = t.selected, action = function()
            mp.set_property_number("sid", t.id)
            mp.osd_message("Subtitles: " .. track_label(t), 2)
        end})
    end
    items[1].current = not any
    if not live then   -- right under Off, so it is always in view (files can have dozens of subtitle tracks)
        table.insert(items, 2, {label = "Find more subtitles…", action = function()
            mp.osd_message("Looking for subtitles…", 15)
            mp.commandv("script-message", "streaminc", "subtitles")
        end})
    end
    open_menu("Subtitles", items)
end

local function channels_menu()
    local items = {}
    local cur = mp.get_property_number("playlist-pos", 0)
    for i, e in ipairs(mp.get_property_native("playlist", {})) do
        table.insert(items, {label = e.title or e.filename, current = (i - 1) == cur, action = function()
            mp.set_property_number("playlist-pos", i - 1)
        end})
    end
    if #items > 0 then open_menu("Channels", items) end
end


-- ---------------------------------------------------------------- chapters and ⚙ settings

local function chapters_menu()
    local items = {}
    local cur = mp.get_property_number("chapter", -1)
    for i, c in ipairs(mp.get_property_native("chapter-list", {})) do
        table.insert(items, {label = fmt(c.time) .. "   " .. (c.title or ("Chapter " .. i)), current = (i - 1) == cur,
                             action = function() mp.set_property_number("chapter", i - 1) end})
    end
    if #items > 0 then open_menu("Chapters", items) end
end

local function choice_menu(title, values, current, apply)
    local items = {}
    for _, v in ipairs(values) do
        table.insert(items, {label = v[1], current = v[2] == current, action = function() apply(v[2]); mp.osd_message(title .. ": " .. v[1], 2) end})
    end
    open_menu(title, items)
end

local function aspect_now()
    if (mp.get_property_number("panscan", 0) or 0) > 0 then return "zoom" end
    local v = mp.get_property("video-aspect-override", "no")
    if v == "no" or v == "-1" or v == "" then return "auto" end
    return v
end

local function sleep_set(v)
    for _, t in pairs({sleep.warn, sleep.fire}) do t:kill() end
    sleep = {mode = "off"}
    if v == "end" then
        sleep.mode = "end"
        mp.commandv("script-message", "streaminc", "sleep", "end")
        return
    end
    mp.commandv("script-message", "streaminc", "sleep", "off")
    if v == "off" then return end
    sleep.mode, sleep.at = "min", mp.get_time() + v * 60
    sleep.warn = mp.add_timeout(math.max(1, v * 60 - 60), function()
        mp.osd_message("☾ Sleep timer: stopping in 1 minute (⚙ Settings to change it)", 8) end)
    sleep.fire = mp.add_timeout(v * 60, function()
        sleep.mode = "off"
        mp.commandv("script-message", "streaminc", "sleep", "now")
    end)
end

local function gear_menu()
    local speed = mp.get_property_number("speed", 1)
    local delay = mp.get_property_number("sub-delay", 0)
    local stats_on = false
    local items = {
        {label = "Aspect ratio     " .. aspect_now(), action = function()
            choice_menu("Aspect ratio", {{"Auto", "auto"}, {"16:9", "16:9"}, {"4:3", "4:3"}, {"2.35:1", "2.35:1"}, {"Zoom (fill the screen)", "zoom"}},
                        aspect_now(), function(v)
                if v == "zoom" then mp.set_property("video-aspect-override", "no"); mp.set_property_number("panscan", 1)
                else mp.set_property_number("panscan", 0); mp.set_property("video-aspect-override", v == "auto" and "no" or v) end
            end) end},
        {label = string.format("Speed     %.2g×", speed), action = function()
            choice_menu("Speed", {{"0.75×", 0.75}, {"Normal", 1}, {"1.25×", 1.25}, {"1.5×", 1.5}, {"2×", 2}}, speed,
                        function(v) mp.set_property_number("speed", v) end) end},
        {label = string.format("Subtitle sync     %+.1f s", delay), action = function()
            local vals = {}
            for d = -30, 30, 5 do table.insert(vals, {string.format("%+.1f s", d / 10), d / 10}) end
            choice_menu("Subtitle sync (later +, earlier −)", vals, math.floor(delay * 2 + 0.5) / 2,
                        function(v) mp.set_property_number("sub-delay", v) end) end},
        {label = "Subtitle background     " .. label_of(SUB_BACKS, prefs.subBack or "outline"), action = function()
            choice_menu("Subtitle background", SUB_BACKS, prefs.subBack or "outline",
                        function(v) prefs.subBack = v; apply_sub_style(); save_prefs() end) end},
        {label = "Subtitle size     " .. label_of(SUB_SIZES, tonumber(prefs.subSize) or 55), action = function()
            choice_menu("Subtitle size", SUB_SIZES, tonumber(prefs.subSize) or 55,
                        function(v) prefs.subSize = v; apply_sub_style(); save_prefs() end) end},
        {label = "Sleep timer     " .. sleep_label(), action = function()
            local vals = {{"Off", "off"}, {"15 minutes", 15}, {"30 minutes", 30}, {"45 minutes", 45}, {"1 hour", 60}, {"1½ hours", 90}}
            if not live then table.insert(vals, {"At the end of this one", "end"}) end
            choice_menu("Sleep timer", vals, sleep.mode == "min" and -1 or sleep.mode, sleep_set) end},
        {label = "Stats for nerds", action = function() mp.command("script-binding stats/display-stats-toggle") end},
    }
    -- v2.0: night sound (quiet loud bits, lift the voices), save this moment, continue on another screen
    if on("pnight") then
        local night = false
        for _, f in ipairs(mp.get_property_native("af", {}) or {}) do if f.label == "night" then night = true end end
        table.insert(items, {label = "Night sound     " .. (night and "On" or "Off"), action = function()
            mp.commandv("af", "toggle", "@night:lavfi=[dynaudnorm=f=250:g=15:p=0.7]")
            mp.osd_message(night and "Night sound off" or "Night sound on: loud scenes are softer, voices clearer", 3)
        end})
    end
    if on("pmoment") and not live then
        table.insert(items, {label = "★ Save this moment", action = function()
            mp.commandv("script-message", "streaminc", "moment", tostring(math.floor(mp.get_property_number("time-pos", 0))))
        end})
    end
    if on("phand") and not live then
        table.insert(items, {label = "📱 Continue on another screen", action = function()
            mp.commandv("script-message", "streaminc", "handoff")
        end})
    end
    open_menu("Settings", items)
end

-- ---------------------------------------------------------------- the bar's focus and keys

local OSD_KEYS = {"LEFT", "RIGHT", "UP", "DOWN", "ENTER", "KP_ENTER", "ESC", "BS"}

local function row_items()
    if osd.row == "progress" then return {"bar"} end
    return osd.row == "controls" and CONTROLS or tabs()
end

-- the progress bar: ←/→ move the knob (10 s, held: 30 s, then 1 min); it jumps there when you stop, or on OK
local scrub_timer
local function scrub_apply()
    if scrub_timer then scrub_timer:kill() end
    if osd.scrub then mp.commandv("seek", tostring(osd.scrub), "absolute"); osd.scrub = nil end
end
local function scrub(d)
    local dur = mp.get_property_number("duration", 0)
    if dur <= 0 then return end
    local now = mp.get_time()
    osd.streak = (osd.last_scrub and now - osd.last_scrub < 0.45) and (osd.streak or 0) + 1 or 0
    osd.last_scrub = now
    local step = (osd.streak < 6) and 10 or ((osd.streak < 18) and 30 or 60)
    local from = osd.scrub or mp.get_property_number("time-pos", 0)
    osd.scrub = math.max(0, math.min(dur - 1, from + d * step))
    if scrub_timer then scrub_timer:kill() end
    scrub_timer = mp.add_timeout(0.8, scrub_apply)
    show_info(6)
end

local function press()
    local items = row_items()
    local what = items[osd.pos]
    if what == "bar" then
        if osd.scrub then scrub_apply() else mp.command("cycle pause") end
        show_info(6); return
    end
    if what == "back10" then mp.commandv("seek", "-10")
    elseif what == "fwd10" then mp.commandv("seek", "10")
    elseif what == "play" then mp.command("cycle pause")
    elseif what == "cc" then subs_menu()
    elseif what == "audio" then audio_menu()
    elseif what == "gear" then gear_menu()
    elseif what == "info" then osd.panel = (osd.panel == "info") and nil or "info"
    elseif what == "chapters" then chapters_menu() end
    show_info(6)
end

local function move(d)
    if osd.row == "progress" then scrub(d); return end
    local n = #row_items()
    osd.pos = math.max(1, math.min(n, osd.pos + d))
    show_info(6)
end

local ROWS = {"progress", "controls", "tabs"}       -- top to bottom
local function switch_row(d)
    local i = 1
    for n, r in ipairs(ROWS) do if r == osd.row then i = n end end
    local row = ROWS[math.max(1, math.min(#ROWS, i + d))]
    if row == osd.row then return end
    scrub_apply()
    osd.row = row
    osd.pos = (row == "controls") and 2 or 1
    show_info(6)
end

osd_bind = function()
    mp.add_forced_key_binding("LEFT", "streaminc-osd-LEFT", steady(function() move(-1) end), {repeatable = true, complex = true})
    mp.add_forced_key_binding("RIGHT", "streaminc-osd-RIGHT", steady(function() move(1) end), {repeatable = true, complex = true})
    mp.add_forced_key_binding("DOWN", "streaminc-osd-DOWN", function() switch_row(1) end)
    mp.add_forced_key_binding("UP", "streaminc-osd-UP", function() switch_row(-1) end)
    for _, k in ipairs({"ENTER", "KP_ENTER"}) do mp.add_forced_key_binding(k, "streaminc-osd-" .. k, press) end
    for _, k in ipairs({"ESC", "BS"}) do mp.add_forced_key_binding(k, "streaminc-osd-" .. k, close_osd) end
end

osd_unbind = function()
    for _, k in ipairs(OSD_KEYS) do mp.remove_key_binding("streaminc-osd-" .. k) end
end

close_osd = function()
    if not osd.open then return end
    scrub_apply()
    osd.open, osd.panel = false, nil
    osd_unbind()
    if mp.get_property_bool("pause", false) then draw_info() else info:remove() end
end

local function open_osd()
    if live then show_info(5); return end
    if not osd.open then
        osd.open, osd.row, osd.pos = true, "controls", 2
        osd_bind()
    end
    show_info(6)
end

mp.add_key_binding(nil, "channels", channels_menu)
mp.add_key_binding(nil, "ok", function() if live then mp.command("cycle pause"); draw_info() else open_osd() end end)
mp.add_key_binding(nil, "playpause", function() mp.command("cycle pause"); show_info(5) end)
mp.add_key_binding(nil, "info", function() show_info(5) end)
mp.add_key_binding(nil, "audio", audio_menu)
mp.add_key_binding(nil, "subs", subs_menu)
mp.add_key_binding(nil, "seekback", function() mp.commandv("seek", "-10"); show_info(4) end)
mp.add_key_binding(nil, "seekfwd", function() mp.commandv("seek", "10"); show_info(4) end)
mp.register_event("file-loaded", function() show_info(5) end)
mp.observe_property("osd-dimensions", "native", function() if info.data ~= "" then draw_info() end; draw_menu() end)

-- streaminc sends what the bridge's subtitle services found; choosing one asks streaminc to add it (the movie plays on)
mp.register_script_message("streaminc-results", function(json)
    mp.osd_message("", 0)
    local list = utils.parse_json(json or "[]") or {}
    if #list == 0 then mp.osd_message("No subtitles found on the bridge's services", 4); return end
    local items = {}
    for _, r in ipairs(list) do
        table.insert(items, {label = r.label, action = function()
            mp.osd_message("Loading the subtitle…", 10)
            mp.commandv("script-message", "streaminc", "pick", r.id)
        end})
    end
    open_menu(string.format("Subtitles from the bridge (%d)", #list), items)
end)
mp.register_script_message("streaminc-note", function(msg) mp.osd_message(msg or "", 4) end)

-- ------------------------------------------------------------------ skip intro / recap, Up next at the credits
-- streaminc sends what the bridge knows about this file (chapters, your markers, automatic detection):
-- {ranges = {{s=, e=, label="intro"|"recap"}}, credits = seconds, mode = "auto"|"button"|"off",
--  next = "S1E2 · Title" (when there is a next episode), autonext = true|false}
local segs = nil
local extra = mp.create_osd_overlay("ass-events")
local skipped, skip_at, skip_range = {}, 0, nil
local nxt = nil             -- {left = seconds, dismissed = bool} while the Up next card shows
local bound = nil
local BLUE, BLUE_DEEP = "FFB48D", "E6865A"     -- the TV box's accent colours (ASS colours are BGR)

local function unbind_extra()
    if not bound then return end
    for _, k in ipairs({"ENTER", "KP_ENTER", "ESC", "BS"}) do mp.remove_key_binding("streaminc-x-" .. k) end
    bound = nil
end

local function bind_extra(kind, ok, back)
    if bound == kind then return end
    unbind_extra()
    for _, k in ipairs({"ENTER", "KP_ENTER"}) do mp.add_forced_key_binding(k, "streaminc-x-" .. k, ok) end
    if back then for _, k in ipairs({"ESC", "BS"}) do mp.add_forced_key_binding(k, "streaminc-x-" .. k, back) end end
    bound = kind
end

local function card(lines, wide)
    local w, h = screen()
    local s = h / 1080
    local a = assdraw.ass_new()
    local x1, y1 = w - 60 * s, h - 70 * s
    local x0, y0 = x1 - (wide and 760 or 420) * s, y1 - (#lines * 52 + 40) * s
    box(a, x0, y0, x1, y1, "301508", "10", 18 * s)
    box(a, x0, y0, x0 + 8 * s, y1, BLUE, "00")
    for i, l in ipairs(lines) do
        text(a, s, x0 + 36 * s, y0 + (20 + 52 * (i - 1) + 26) * s, 4, l[2] or 34, l[3] or WHITE, l[1], l[4])
    end
    extra.res_x, extra.res_y, extra.data = w, h, a.text
    extra:update()
end

local function hide_extra()
    if extra.data ~= "" then extra.data = ""; extra:remove() end
    unbind_extra()
end

local function do_skip()
    local r = skip_range
    if not r then return end
    skipped[r.s] = true
    mp.commandv("seek", tostring(r.e), "absolute")
    mp.osd_message(r.label == "recap" and "Recap skipped" or "Intro skipped", 2)
    hide_extra()
end

local function go_next()
    hide_extra()
    if segs then segs.next = nil end
    nxt = nil
    mp.commandv("script-message", "streaminc", "next")
end

local function keep_watching()
    if nxt then nxt.dismissed = true end
    hide_extra()
end

mp.add_periodic_timer(0.25, function()
    if not segs or live then return end
    local pos = mp.get_property_number("time-pos")
    local dur = mp.get_property_number("duration")
    if not pos then return end
    if osd.open or menu_state then hide_extra(); return end     -- the bar and the menus keep the remote
    local paused = mp.get_property_bool("pause", false)
    -- the intro / the recap
    local hit = nil
    for _, r in ipairs(segs.ranges or {}) do
        if pos >= r.s and pos < r.e - 1 and not skipped[r.s] then hit = r end
    end
    if hit and segs.mode == "auto" and not paused then
        skip_range = hit
        do_skip()
        return
    end
    if hit and segs.mode == "button" then
        if skip_range ~= hit then skip_range, skip_at = hit, mp.get_time() end
        if mp.get_time() - skip_at < 10 or paused then
            card({{(hit.label == "recap" and "⏭  Skip recap" or "⏭  Skip intro"), 36, WHITE, true},
                  {"OK to skip", 26, MUTED}})
            bind_extra("skip", do_skip)
        else
            hide_extra()
        end
        return
    end
    skip_range = nil
    -- the credits: Up next with a 10-second countdown (Back: keep watching)
    if segs.next and segs.autonext and sleep.mode ~= "end" and segs.credits and dur and pos >= segs.credits and pos < dur - 2 then
        nxt = nxt or {left = 10, dismissed = false}
        if nxt.dismissed then hide_extra(); return end
        if not paused then nxt.left = nxt.left - 0.25 end
        if nxt.left <= 0 then go_next(); return end
        card({{"Up next in " .. math.ceil(nxt.left), 28, BLUE},
              {segs.next, 36, WHITE, true},
              {"OK play now   ·   Back keep watching", 26, MUTED}}, true)
        bind_extra("next", go_next, keep_watching)
        return
    end
    if nxt and segs.credits and pos < segs.credits then nxt = nil end   -- went back before the credits
    hide_extra()
end)

mp.register_script_message("streaminc-segments", function(json)
    segs = utils.parse_json(json or "{}")
    skipped, skip_range, nxt = {}, nil, nil
end)
mp.register_event("end-file", function() hide_extra() end)

-- the TV's refresh rate follows the film (Control → TV boxes): once per file, as soon as its frame rate is known,
-- wait (paused) while streaminc switches the TV and the TV shows a picture again; at most 8 s
if mp.get_opt("streaminc-rate") == "yes" then
    local asked, waiting, safety = false, false, nil
    local function go_on()
        if safety then safety:kill(); safety = nil end
        if waiting then waiting = false; mp.set_property_bool("pause", false) end
    end
    mp.register_script_message("streaminc-rate-done", go_on)
    mp.register_event("file-loaded", function() asked = false end)
    mp.observe_property("container-fps", "number", function(_, fps)
        if asked or not fps or fps <= 0 then return end
        asked = true
        if not mp.get_property_bool("pause", false) then
            waiting = true
            mp.set_property_bool("pause", true)
        end
        safety = mp.add_timeout(8, go_on)
        mp.commandv("script-message", "streaminc", "rate", string.format("%.4f", fps))
    end)
end
