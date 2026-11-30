-- streaminc inside mpv: an overlay made for a TV remote (no mouse).
--  * the info bar (title, progress, time): on any key, stays while paused, fades 4 s after playback goes on
--  * ↑ audio menu, ↓ subtitles menu (Off, the tracks, "Find more subtitles…"): ↑/↓ move, OK choose, Back close
-- streaminc's keys (movie.conf) call: script-binding streaminc/ok, /info, /audio, /subs
local mp = require "mp"
local assdraw = require "mp.assdraw"

local info = mp.create_osd_overlay("ass-events")
local menu = mp.create_osd_overlay("ass-events")
local hide_timer = nil
local menu_state = nil          -- {title=, items={{label=, action=fn, current=bool}}, pos=}
local live = mp.get_opt("streaminc-live") == "yes"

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

local function draw_info()
    local w, h = screen()
    local s = h / 1080
    local pos = mp.get_property_number("time-pos", 0)
    local dur = mp.get_property_number("duration", 0)
    local paused = mp.get_property_bool("pause", false)
    local a = assdraw.ass_new()
    -- a dark band at the bottom
    a:new_event(); a:pos(0, 0); a:append("{\\bord0\\shad0\\1c&H000000&\\1a&H50&}")
    a:draw_start(); a:rect_cw(0, h - 230 * s, w, h); a:draw_stop()
    -- title
    a:new_event(); a:pos(72 * s, h - 200 * s); a:an(7)
    a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HF9EEE9&\\b1}", math.floor(44 * s)))
    a:append(esc(mp.get_property("media-title", "")))
    if not live and dur > 0 then
        local x0, x1, y = 72 * s, w - 72 * s, h - 110 * s
        a:new_event(); a:pos(0, 0); a:append("{\\bord0\\shad0\\1c&H808080&\\1a&H60&}")
        a:draw_start(); a:rect_cw(x0, y, x1, y + 10 * s); a:draw_stop()
        a:new_event(); a:pos(0, 0); a:append("{\\bord0\\shad0\\1c&HFFB48D&}")
        a:draw_start(); a:rect_cw(x0, y, x0 + (x1 - x0) * math.min(1, pos / dur), y + 10 * s); a:draw_stop()
        a:new_event(); a:pos(72 * s, h - 75 * s); a:an(7)
        a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HE6D0C6&}", math.floor(32 * s)))
        a:append(fmt(pos) .. (paused and "     ❚❚  paused" or ""))
        a:new_event(); a:pos(w - 72 * s, h - 75 * s); a:an(9)
        a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HC09C8E&}", math.floor(30 * s)))
        a:append("−" .. fmt(dur - pos) .. "    ↑ audio   ↓ subtitles")
    else
        a:new_event(); a:pos(72 * s, h - 110 * s); a:an(7)
        a:append(string.format("{\\fs%d\\bord0\\shad0\\1c&HC09C8E&}", math.floor(30 * s)))
        a:append((paused and "❚❚  paused    " or "") .. "OK channels   ← audio   → subtitles   Menu picture")
    end
    info.res_x, info.res_y, info.data = w, h, a.text
    info:update()
end

local function hide_info()
    if mp.get_property_bool("pause", false) or menu_state then return end
    info:remove()
end

local function show_info(seconds)
    draw_info()
    if hide_timer then hide_timer:kill() end
    hide_timer = mp.add_timeout(seconds or 4, hide_info)
end

-- keep the bar moving while it is up
mp.add_periodic_timer(0.5, function()
    if info.data ~= "" and (mp.get_property_bool("pause", false) or (hide_timer and hide_timer:is_enabled())) then draw_info() end
end)
mp.observe_property("pause", "bool", function(_, p)
    if p then draw_info() else show_info(4) end
end)

-- ---------------------------------------------------------------- menus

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

local function close_menu()
    menu_state = nil
    menu:remove()
    for _, k in ipairs(menu_keys) do mp.remove_key_binding("streaminc-menu-" .. k) end
    show_info(4)
end

local function open_menu(title, items)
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
    mp.add_forced_key_binding("UP", "streaminc-menu-UP", function() move(-1) end, {repeatable = true})
    mp.add_forced_key_binding("DOWN", "streaminc-menu-DOWN", function() move(1) end, {repeatable = true})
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

mp.add_key_binding(nil, "channels", channels_menu)
mp.add_key_binding(nil, "ok", function()
    mp.command("cycle pause")
    draw_info()
end)
mp.add_key_binding(nil, "info", function() show_info(4) end)
mp.add_key_binding(nil, "audio", audio_menu)
mp.add_key_binding(nil, "subs", subs_menu)
mp.register_event("seek", function() if not menu_state then show_info(4) end end)
mp.register_event("file-loaded", function() show_info(5) end)
mp.observe_property("osd-dimensions", "native", function() if info.data ~= "" then draw_info() end; draw_menu() end)
