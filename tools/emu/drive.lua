-- Headless driver for PCSX-Redux (run by tools/emu/redux.sh, normally through drive.py).
-- Everything is configured by environment variables; frames count GPU vsyncs from boot or from the state load.
--
--   PM_STATE   savestate to load first (a file written by PM_SAVE_TO; empty: boot the disc from the BIOS)
--   PM_SEQ     buttons pressed in order, one every PM_EVERY frames (default 30), each held PM_HOLD frames (default 4); "l2+square" holds a chord.
--              Buttons: cross circle square triangle start select up down left right l1 r1 l2 r2;
--              `none` waits one slot. A step `ADDR=VAL` writes RAM at that point instead of pressing.
--   PM_WAIT    frames to wait after loading/booting before the first press (default 10)
--   PM_FRAMES  stop after this many frames (default: the sequence's length plus PM_TAIL slots, default 3)
--   PM_RECACHE N: empty the glyph cache at frame N (every glyph uploaded again)
--   PM_SET     ADDR=VAL[,..] written once after the state loads   (ADDR hex, 80xxxxxx or a RAM offset;
--   PM_POKE    ADDR=VAL[,..] written every frame                    VAL decimal or 0x hex;
--                                                                   ADDR=VAL:b / :h / :w for 8/16/32 bits, default :h)
--   PM_REG     PC:REG=VAL[,..] sets a CPU register whenever execution reaches PC (force a random roll or a branch;
--              REG is a MIPS name: v0 a0 t1 ...). Prints each hit.
--   PM_OUT     output directory (shots NNNNNN.ppm, unique screens u<n>.ppm + screens.tsv, ram.bin, log.txt)
--   PM_SHOT    also shoot every PM_SHOT frames (0: off). A shot is always taken just before each press.
--   PM_SAVE_AT frame to write a savestate to PM_SAVE_TO (absolute path); PM_SAVE_AT=end saves at the stop
--   PM_VRAM    1: write the 1024x512 16-bit VRAM to PM_OUT/vram.bin at the stop
--   PM_DUMP    1: write the 2 MiB of main RAM to PM_OUT/ram.bin at the stop
--   PM_EXEC    PC[,PC..] logs every hit of those instructions (ra, a0-a2, t0, t1) to PM_OUT/exec.log, from frame
--              PM_EXEC_FROM on
--   PM_WATCH   ADDR:LEN logs the PC of every write to that RAM range (once per PC) to PM_OUT/writes.log
--   PM_RWATCH  ADDR:LEN the same for reads (any address, e.g. the BIOS font at BFC66000) -> reads.log
--   PM_TEXT    1: log every string the glyph drawer (0x80025F8C, string in a3) is given, once per distinct
--              (address, codes), to PM_OUT/text.tsv (frame, address, u16 codes in hex)
--   PM_SCENES  1: every distinct screen of text to PM_OUT/scenes.tsv: strings, numbers and window boxes with their
--              positions (tools/emu/rooms.py measures the room of each string from it)
--   PM_STOP    PC: end the run when this instruction runs (a forced event has returned)
--   PM_SPEED   times real time (default 20); frame counts do not change
--   PM_AUTO    BUTTON[/BUTTON..]:N after the sequence, press the next BUTTON of the list every N frames until PM_FRAMES; a shot t<frame>.ppm is taken
--              before a press when new text was drawn since the last one
--   PM_IDLE    N: with PM_AUTO, stop once no new text has been drawn for N frames

PCSX.settings.emulator['8Megs'] = (os.getenv('PM_8MB') == '1')  -- a console has 2 MB RAM, 1 MB VRAM
PCSX.settings.emulator['2MBVRAM'] = (os.getenv('PM_8MB') == '1')
PCSX.settings.emulator.Dynarec = (os.getenv("PM_DYNAREC") == "1")
PCSX.settings.spu.Speed = tonumber(os.getenv('PM_SPEED') or '20')  -- times real time; frame counts do not change
local out = os.getenv('PM_OUT') or 'build/drive/tmp'
local log = assert(io.open(out .. '/log.txt', 'w'))
local function say(fmt, ...) local s = string.format(fmt, ...); log:write(s, '\n'); log:flush(); print(s) end

local every = tonumber(os.getenv('PM_EVERY') or '30')
local hold = tonumber(os.getenv('PM_HOLD') or '4')
local wait = tonumber(os.getenv('PM_WAIT') or '10')
local shot_every = tonumber(os.getenv('PM_SHOT') or '0')
local seq = {}
for s in (os.getenv('PM_SEQ') or ''):gmatch('[^,]+') do seq[#seq + 1] = s end
local total = tonumber(os.getenv('PM_FRAMES') or '') or (wait + every * (#seq + tonumber(os.getenv('PM_TAIL') or '3')))

local function parse_val(s) return s:sub(1, 2) == '0x' and tonumber(s:sub(3), 16) or tonumber(s) end
local function parse_writes(spec)
  local t = {}
  for a, v, w in (spec or ''):gmatch('(%x+)=(%w+):?([bhw]?)') do t[#t + 1] = {bit.band(tonumber(a, 16), 0x1FFFFF), parse_val(v), w ~= '' and w or 'h'} end
  return t
end
local sets, pokes = parse_writes(os.getenv('PM_SET')), parse_writes(os.getenv('PM_POKE'))
-- PM_LATE  FRAME:ADDR=VAL,... pokes that start at that frame
local late_from, late = (os.getenv('PM_LATE') or ''):match('^(%d+):(.*)$')
late_from, late = tonumber(late_from) or math.huge, parse_writes(late)

local ram = ffi.cast('uint8_t*', PCSX.getMemPtr())
local function write(w)
  local a, v, size = w[1], w[2], w[3]
  ram[a] = bit.band(v, 0xFF)
  if size ~= 'b' then ram[a + 1] = bit.band(bit.rshift(v, 8), 0xFF) end
  if size == 'w' then ram[a + 2] = bit.band(bit.rshift(v, 16), 0xFF); ram[a + 3] = bit.band(bit.rshift(v, 24), 0xFF) end
end

local B = PCSX.CONSTS.PAD.BUTTON
local NAMES = {cross = 'CROSS', circle = 'CIRCLE', square = 'SQUARE', triangle = 'TRIANGLE', start = 'START',
  select = 'SELECT', up = 'UP', down = 'DOWN', left = 'LEFT', right = 'RIGHT', l1 = 'L1', r1 = 'R1', l2 = 'L2', r2 = 'R2'}
local pad = PCSX.SIO0.slots[1].pads[1]

local function shot(path)
  local s = PCSX.GPU.takeScreenShot()
  local t = s.data
  local n = type(t.size) == 'function' and t:size() or t.size
  local w, h, data = s.width, s.height, ffi.string(t.data, n)
  local f = assert(io.open(path, 'wb'))
  f:write(string.format('P6\n%d %d\n255\n', w, h))
  if n >= w * h * 3 then f:write(data:sub(1, w * h * 3))
  else
    local px = {}
    for i = 1, w * h do
      local lo, hi = data:byte(i * 2 - 1, i * 2)
      local v = lo + hi * 256
      px[#px + 1] = string.char(bit.band(v, 31) * 8, bit.band(bit.rshift(v, 5), 31) * 8, bit.band(bit.rshift(v, 10), 31) * 8)
      if #px >= 4096 then f:write(table.concat(px)); px = {} end
    end
    f:write(table.concat(px))
  end
  f:close()
  return data
end

local function save_state(path)
  local f = Support.File.open(path, 'TRUNCATE')
  f:writeMoveSlice(PCSX.createSaveState())
  f:close()
  say('saved state %s', path)
end

-- breakpoints only fire with the debugger on (the dynarec skips them otherwise)
for _, v in ipairs({'PM_REG', 'PM_EXEC', 'PM_WATCH', 'PM_RWATCH', 'PM_TEXT', 'PM_SCENES', 'PM_STOP'}) do
  if (os.getenv(v) or '') ~= '' then PCSX.settings.emulator.Debug.Debug = true end
end
local frame, started, held = 0, false, nil
local auto_list, auto_every = (os.getenv('PM_AUTO') or ''):match('([%w/]+):(%d+)')
auto_every = tonumber(auto_every)
local auto_buttons, auto_at = {}, 0
for b in (auto_list or ''):gmatch('%w+') do auto_buttons[#auto_buttons + 1] = b end
local idle_limit = tonumber(os.getenv('PM_IDLE') or '')
local last_text, unshot_text = 0, false
local halt_at = nil
local done_at = tonumber(os.getenv('PM_DONE') or '', 16)  -- PM_DONE: stop once the byte there is 1 (a forced event returned)
if done_at then done_at = bit.band(done_at, 0x1FFFFF) end
local uniq, last_screen = 0, nil
local index = assert(io.open(out .. '/screens.tsv', 'w'))
local function unique_shot()
  local tmp = out .. '/.cur.ppm'
  local data = shot(tmp)
  if data ~= last_screen then
    last_screen = data
    uniq = uniq + 1
    os.rename(tmp, string.format('%s/u%03d.ppm', out, uniq))
    index:write(string.format('%d\t%d\t%s\n', uniq, frame, seq[math.floor((frame - wait) / every) + 1] or '-')); index:flush()
  else os.remove(tmp) end
end

local stopped = false
local function dump_vram(path)
  local v = PCSX.GPU.getVRAM()
  local n = type(v.size) == 'function' and v:size() or v.size
  local ptr = type(v.data) == 'function' and v:data() or v.data
  local f = assert(io.open(path, 'wb')); f:write(ffi.string(ptr, n)); f:close()
end

local function stop()
  if stopped then return end
  stopped = true
  do local r = PCSX.getRegisters(); say('pc=%08x ra=%08x', r.pc, r.GPR.n.ra) end
  if os.getenv('PM_SAVE_AT') == 'end' then save_state(os.getenv('PM_SAVE_TO')) end
  unique_shot()
  if os.getenv('PM_VRAM') == '1' then  -- 1024x512 16-bit VRAM -> vram.bin
    dump_vram(out .. '/vram.bin')
  end
  if os.getenv('PM_DUMP') == '1' then
    local f = assert(io.open(out .. '/ram.bin', 'wb')); f:write(ffi.string(ram, 0x200000)); f:close()
  end
  say('OK %d frames, %d unique screens', frame, uniq)
  log:close(); index:close()
  PCSX.quit(0)
end

local function start()
  started = true
  frame = 0
  for pc, r, v in (os.getenv('PM_REG') or ''):gmatch('(%x+):(%w+)=(%w+)') do
    local addr, val = tonumber(pc, 16), parse_val(v)
    _G['BP_' .. pc .. r] = PCSX.addBreakpoint(addr, 'Exec', 4, 'force ' .. r, function()
      PCSX.getRegisters().GPR.n[r] = val
      say('f%d forced %s=%d at %08x', frame, r, val, addr)
      return true  -- keep the breakpoint (false removes it)
    end)
  end
  -- PM_EXEC=PC[,PC..]: log each hit of those instructions (frame, ra, a0..a2), up to 200 per PC, to PM_OUT/exec.log
  local el = nil
  for pc in (os.getenv('PM_EXEC') or ''):gmatch('%x+') do
    el = el or assert(io.open(out .. '/exec.log', 'w'))
    local n, from = 0, tonumber(os.getenv('PM_EXEC_FROM') or '0')
    _G['BPX_' .. pc] = PCSX.addBreakpoint(tonumber(pc, 16), 'Exec', 4, 'exec ' .. pc, function()
      if frame >= from then n = n + 1 end
      if frame >= from and n <= 200 then
        local g = PCSX.getRegisters().GPR.n
        local function u32(a) a = bit.band(a, 0x1FFFFF); return ram[a] + ram[a + 1] * 256 + ram[a + 2] * 65536 + ram[a + 3] * 16777216 end
        local gp = tonumber(g.gp)
        local tp = u32(gp + 0x330)
        local ti = u32(gp + 0x144)
        local sp = tonumber(g.sp)
        local st = {}
        for k = 0, 11 do st[#st + 1] = string.format('%08x', u32(sp + 0x10 + k * 4)) end
        el:write(string.format('frame %d pc %s ra %08x a0 %08x a1 %08x a2 %08x a3 %08x v0 %08x v1 %08x t0 %08x t1 %08x t4 %08x t6 %08x t7 %08x gp %08x tp %08x ti %08x st %s\n', frame, pc, tonumber(g.ra), tonumber(g.a0), tonumber(g.a1), tonumber(g.a2), tonumber(g.a3), tonumber(g.v0), tonumber(g.v1), tonumber(g.t0), tonumber(g.t1), tonumber(g.t4), tonumber(g.t6), tonumber(g.t7), gp, tp, ti, table.concat(st, ' ')))
        local peek = os.getenv('PM_EXEC_PEEK')  -- ADDR: also the 4 words there
        if peek and peek ~= '' then
          local w = ffi.cast('uint32_t*', ram + bit.band(tonumber(peek, 16), 0x7FFFFC))
          el:write(string.format('  [%s] %08x %08x %08x %08x\n', peek, tonumber(w[0]), tonumber(w[1]), tonumber(w[2]), tonumber(w[3])))
        end
        local mem = os.getenv('PM_EXEC_MEM')  -- 1 (or a2), a0, a1: also the 5 words at that register
        if mem == '1' or mem == 'a0' or mem == 'a1' or mem == 'a2' then
          local reg = (mem == '1') and 'a2' or mem
          local a = bit.band(tonumber(g[reg]), 0x7FFFFC)
          local w = ffi.cast('uint32_t*', ram + a)
          el:write(string.format('  [' .. reg .. '] %08x %08x %08x %08x %08x\n', tonumber(w[0]), tonumber(w[1]), tonumber(w[2]), tonumber(w[3]), tonumber(w[4])))
        end
        el:flush()
      end
      return true  -- keep the breakpoint (false removes it)
    end)
  end
  if os.getenv('PM_TEXT') == '1' then
    local tl, seen = assert(io.open(out .. '/text.tsv', 'w')), {}
    tl:write('frame\taddress\tcodes\n')
    _G.BPX_TEXT = PCSX.addBreakpoint(0x80025F8C, 'Exec', 4, 'text log', function()
      local a = tonumber(PCSX.getRegisters().GPR.n.a3)
      local at, codes = bit.band(a, 0x1FFFFE), {}
      for _ = 1, 128 do
        local c = ram[at] + ram[at + 1] * 256
        if c == 0 then break end
        codes[#codes + 1] = string.format('%04x', c)
        at = at + 2
      end
      local line = string.format('%08x\t%s', a, table.concat(codes, ' '))
      if not seen[line] then
        seen[line] = true
        last_text, unshot_text = frame, true
        tl:write(string.format('%d\t%s\n', frame, line))
        tl:flush()
      end
      return true
    end)
  end
  if os.getenv('PM_SCENES') == '1' then
    local sf, seen, items, scenes = assert(io.open(out .. '/scenes.tsv', 'w')), {}, {}, 0
    sf:write('scene\tframe\tkind\tx\ty\tw_or_address\th_or_codes\n')
    local function s16(v) v = bit.band(tonumber(v), 0xFFFF); return v >= 0x8000 and v - 0x10000 or v end
    local function add(...) items[#items + 1] = table.concat({...}, '\t') end
    _G.BPS_TEXT = PCSX.addBreakpoint(0x80025F8C, 'Exec', 4, 'scene text', function()
      local g = PCSX.getRegisters().GPR.n
      local a = tonumber(g.a3)
      local at, codes = bit.band(a, 0x1FFFFE), {}
      for _ = 1, 64 do
        local c = ram[at] + ram[at + 1] * 256
        if c == 0 then break end
        codes[#codes + 1] = string.format('%04x', c)
        at = at + 2
      end
      add('text', s16(g.a0), s16(g.a1), string.format('%08x', a), table.concat(codes, ' '))
      return true
    end)
    _G.BPS_NUM = PCSX.addBreakpoint(0x80036280, 'Exec', 4, 'scene number', function()
      local g = PCSX.getRegisters().GPR.n
      add('number', s16(g.a0), s16(g.a1), '', '')
      return true
    end)
    _G.BPS_BOX = PCSX.addBreakpoint(0x80036C38, 'Exec', 4, 'scene box', function()
      local g = PCSX.getRegisters().GPR.n
      add('box', s16(g.a0), s16(g.a1), s16(g.a2), s16(g.a3))
      return true
    end)
    -- windows drawn from a sprite record (battle): x, y, w, h at +4..+0xA, moved by a1, a2
    for i, pc in ipairs({0x80028DBC, 0x80029204}) do
      _G['BPS_PANEL' .. i] = PCSX.addBreakpoint(pc, 'Exec', 4, 'scene panel', function()
        local g = PCSX.getRegisters().GPR.n
        local r = bit.band(tonumber(g.a0), 0x1FFFFE)
        local function h(o) return s16(ram[r + o] + ram[r + o + 1] * 256) end
        add('panel', h(4) + s16(g.a1), h(6) + s16(g.a2), h(8), h(10))
        return true
      end)
    end
    _G.BPS_FLIP = PCSX.addBreakpoint(0x80025C48, 'Exec', 4, 'scene end', function()
      if #items > 0 and scenes < 3000 then
        add('screen', ram[0x93B38] + ram[0x93B39] * 256, ram[0x93B40] + ram[0x93B41] * 256, '', '')
        local sig = table.concat(items, '\n')
        if not seen[sig] then
          seen[sig], scenes = true, scenes + 1
          for _, i in ipairs(items) do sf:write(string.format('%d\t%d\t%s\n', scenes, frame, i)) end
          sf:flush()
        end
      end
      items = {}
      return true
    end)
  end
  local stop_pc = tonumber(os.getenv('PM_STOP') or '', 16)
  if stop_pc then
    _G.BP_STOP = PCSX.addBreakpoint(stop_pc, 'Exec', 4, 'stop', function()
      if not halt_at then say('returned at frame %d', frame); halt_at = frame - 118 end
      return true
    end)
  end
  -- PM_OTWALK=PC: at that instruction, walk the GPU packet chain from a0 (an ordering table about to be drawn) and
  -- (PM_OTWALK_PTR=1: from the word at a0+4) log each packet's address, size and command word to PM_OUT/ot.log (frames from PM_EXEC_FROM, up to 20 walks)
  local otpc = os.getenv('PM_OTWALK')
  if otpc and otpc ~= '' then
    local ol = assert(io.open(out .. '/ot.log', 'w'))
    local walks, from = 0, tonumber(os.getenv('PM_EXEC_FROM') or '0')
    _G.BPX_OT = PCSX.addBreakpoint(tonumber(otpc, 16), 'Exec', 4, 'ot walk', function()
      if frame < from or walks >= 20 then return true end
      walks = walks + 1
      local g = PCSX.getRegisters().GPR.n
      local a, n = bit.band(tonumber(g.a0), 0x7FFFFC), 0
      if os.getenv('PM_OTWALK_PTR') == '1' then a = bit.band(tonumber(ffi.cast('uint32_t*', ram + a)[1]), 0x7FFFFC) end  -- a0 = {?, chain}
      ol:write(string.format('frame %d a0 %08x\n', frame, tonumber(g.a0)))
      while n < 400 do
        local w = ffi.cast('uint32_t*', ram + a)
        local tag = tonumber(w[0])
        local len = bit.rshift(tag, 24)
        if len > 0 then
          local parts = {}
          for i = 1, math.min(len, 4) do parts[#parts + 1] = string.format('%08x', tonumber(w[i])) end
          ol:write(string.format('  %06x len %d %s\n', a, len, table.concat(parts, ' ')))
        end
        local nxt = bit.band(tag, 0xFFFFFF)
        if nxt == 0xFFFFFF then break end
        a, n = bit.band(nxt, 0x7FFFFC), n + 1
      end
      ol:flush()
      return true
    end)
  end
  for _, spec in ipairs({{os.getenv('PM_WATCH'), 'Write', 'writes'}, {os.getenv('PM_RWATCH'), 'Read', 'reads'}}) do
  local watch, kind, logname = spec[1], spec[2], spec[3]
  if watch and watch ~= '' then
    local a, n = watch:match('(%x+):(%d+)')
    local seen, wl = {}, assert(io.open(out .. '/' .. logname .. '.log', 'w'))
    _G['BP_' .. kind] = PCSX.addBreakpoint(tonumber(a, 16), kind, tonumber(n), 'watch', function(addr)
      local r = PCSX.getRegisters()
      local pc = tonumber(r.pc)
      if not seen[pc] then
        seen[pc] = true
        wl:write(string.format('frame %d pc %08x ra %08x addr %08x\n', frame, pc, tonumber(r.GPR.n.ra), addr)); wl:flush()
      end
      return true  -- keep the breakpoint (false removes it)
    end)
  end
  end
end

local function tick()
  if not started then return end
  frame = frame + 1
  if os.getenv('PM_VRAM_EVERY') == '1' then dump_vram(string.format('%s/vram_%04d.bin', out, frame)) end
  -- a state load lands at the next frame boundary: one-time writes wait two frames so it can't undo them
  if frame == 2 then for _, w in ipairs(sets) do write(w) end; if #sets > 0 then say('set %d values', #sets) end end
  for _, w in ipairs(pokes) do write(w) end
  if frame >= late_from then for _, w in ipairs(late) do write(w) end end
  if held and frame >= held[2] then for _, b in ipairs(held[1]) do pad.clearOverride(B[b]) end; held = nil end
  local rel = frame - wait
  if rel >= 0 and rel % every == 0 then
    local step = seq[math.floor(rel / every) + 1]
    if step then
      unique_shot()
      local a, v = step:match('^(%x+)=(%w+)')
      if a then write({bit.band(tonumber(a, 16), 0x1FFFFF), parse_val(v), 'h'})
      elseif step ~= 'none' then
        -- 'a+b' is a chord: every button is held together for PM_HOLD frames
        local btns = {}
        for n in step:gmatch('[^+]+') do btns[#btns + 1] = NAMES[n] end
        local ok = #btns > 0
        for _, b in ipairs(btns) do if not b then ok = false end end
        if ok then
          for _, b in ipairs(btns) do pad.setOverride(B[b]) end
          held = {btns, frame + hold}
        else say('unknown step %s', step) end
      end
    end
  end
  if auto_every and rel >= #seq * every and frame % auto_every == 0 then
    if unshot_text then shot(string.format('%s/t%06d.ppm', out, frame)); unshot_text = false end
    if done_at then unique_shot() end
    local button = NAMES[auto_buttons[auto_at % #auto_buttons + 1]]
    auto_at = auto_at + 1
    pad.setOverride(B[button]); held = {{button}, frame + hold}
  end
  if done_at and not halt_at and frame > 5 and ram[done_at] == 1 then say('done at frame %d', frame); halt_at = frame - 90 end
  if halt_at and frame >= halt_at + 120 then  -- let the error message reach the screen
    shot(string.format('%s/t%06d.ppm', out, frame))
    stop()
    return
  end
  if idle_limit and rel >= #seq * every and frame - math.max(last_text, wait + #seq * every) >= idle_limit then
    say('idle: no new text since frame %d', last_text)
    shot(string.format('%s/t%06d.ppm', out, frame))
    stop()
    return
  end
  if shot_every > 0 and frame % shot_every == 0 then shot(string.format('%s/%06d.ppm', out, frame)) end
  local save_at = tonumber(os.getenv('PM_SAVE_AT') or '')
  if save_at and frame == save_at then save_state(os.getenv('PM_SAVE_TO')) end
  if frame >= total then stop() end
end

local state = os.getenv('PM_STATE')
if state and state ~= '' then
  -- Loading straight away races the disc/BIOS start-up: wait a few frames first.
  Loader = PCSX.Events.createEventListener('GPU::Vsync', function()
    frame = frame + 1
    if frame == 5 then
      Loader:remove()
      local f = Support.File.open(state)
      PCSX.loadSaveState(f)
      f:close()
      say('loaded state %s', state)
      start()
    end
  end)
else
  PCSX.hardResetEmulator()  -- so a cold boot starts with the 8 MB set above
  start()
end
Listener = PCSX.Events.createEventListener('GPU::Vsync', function()
  local ok, err = pcall(tick)
  if not ok then say('error: %s', tostring(err)); log:close(); PCSX.quit(1) end
end)
