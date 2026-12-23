-- DuckStation's hotkeys for the `catalog.py play` window. catalog.py turns on kiosk mode, which disables every
-- built-in PCSX-Redux hotkey (F8 there resets the console), so these are the only ones.
--
--   Shift+F1..F10 save slot    F1..F10 load slot    Space (hold) fast forward    Esc pause / resume
--
-- Slots are PM_SLOTS/slot.sstate1..10 (uncompressed; catalog.py reads them as they are).

local dir = assert(os.getenv('PM_SLOTS'), 'PM_SLOTS is required')
local FAST = tonumber(os.getenv('PM_FAST') or '4')
local ESC, SPACE, F1, F10 = 41, 44, 58, 67 -- SDL scancodes
local SHIFT = 3 -- either shift in SDL's modifier mask

local message, until_time = nil, 0
local function say(s)
  message, until_time = s, os.time() + 3
  print(s)
end

local function save(n)
  local f = Support.File.open(string.format('%s/slot.sstate%d', dir, n), 'TRUNCATE')
  f:writeMoveSlice(PCSX.createSaveState())
  f:close()
  say('Saved slot ' .. n)
end

local function load(n)
  local path = string.format('%s/slot.sstate%d', dir, n)
  local probe = io.open(path, 'rb')
  if not probe then return say('Slot ' .. n .. ' is empty') end
  probe:close()
  local f = Support.File.open(path)
  PCSX.loadSaveState(f)
  f:close()
  say('Loaded slot ' .. n)
end

local paused = false
function PM_KEY(e) -- action: 0 up, 1 down, 2 repeat
  local code, action = e.scancode, e.action
  if code == SPACE then
    if action ~= 2 then PCSX.settings.spu.Speed = action == 1 and FAST or 1 end
  elseif action ~= 1 then
    return
  elseif code >= F1 and code <= F10 then
    local n = code - F1 + 1
    if bit.band(e.mods, SHIFT) ~= 0 then save(n) else load(n) end
  elseif code == ESC then
    paused = not paused
    if paused then PCSX.pauseEmulator() else PCSX.resumeEmulator() end
    say(paused and 'Paused' or 'Resumed')
  end
end

PM_LISTENER = PCSX.Events.createEventListener('Keyboard', function(e)
  local ok, err = pcall(PM_KEY, e)
  if not ok then say('hotkey error: ' .. tostring(err)) end
end)

function DrawImguiFrame()
  if not message or os.time() > until_time then return end
  if imgui.Begin('Save states', true) then imgui.TextUnformatted(message) end
  imgui.End()
end
