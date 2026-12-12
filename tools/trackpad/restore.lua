-- SPDX-License-Identifier: MIT
-- Snapshot exactly the changed options inside Hyprland's Lua session.
-- The caller prepends "local trial = ..." and a unique trial key.
assert(eyelinux_trackpad == nil, "trial in progress")
local saved = {}
local function read(key)
    return hl.get_config("input." .. key)
end
local function apply(fields)
    local values = {}
    for key, value in pairs(fields) do
        local member = key:match("^touchpad%.(.+)$")
        if member then
            values.touchpad = values.touchpad or {}
            values.touchpad[member] = value
        else
            values[key] = value
        end
    end
    if next(values) then hl.config({ input = values }) end
end
for key, value in pairs(trial) do
    local current = read(key)
    assert(type(current) == type(value), "unsupported option")
    if current ~= value then saved[key] = current end
end
local function undo()
    if not eyelinux_trackpad or eyelinux_trackpad.key ~= owner then return end
    local restore = {}
    for key, previous in pairs(saved) do
        if read(key) == trial[key] then restore[key] = previous end
    end
    apply(restore)
    eyelinux_trackpad = nil
end
local timer = hl.timer(undo, { timeout = 100000, type = "oneshot" })
assert(timer, "rollback timer unavailable")
eyelinux_trackpad = { key = owner, undo = undo, timer = timer }
local changed = {}
for key in pairs(saved) do changed[key] = trial[key] end
apply(changed)
