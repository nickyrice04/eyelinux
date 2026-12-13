-- SPDX-License-Identifier: MIT
-- One JSON line for a single silent 360-frame, 30 fps presentation.
-- Retain counters in memory because the video output can close before end-file.
local mp = require "mp"
local utils = require "mp.utils"
local sample = { job = "presentation", observations = 0, changed = false }
local counters = {
    "decoder-frame-drop-count", "frame-drop-count", "mistimed-frame-count",
    "vo-delayed-frame-count", "estimated-frame-number"
}

mp.observe_property("time-pos", "number", function(_, t)
    if not t or t < 0 then return end
    sample.observations = sample.observations + 1
    sample.last_time = t
    local backend = mp.get_property("hwdec-current")
    if backend then
        if sample.backend and sample.backend ~= backend then sample.changed = true end
        sample.backend = backend
    end
    for _, key in ipairs(counters) do
        local v = mp.get_property_number(key)
        if v then sample[key] = math.max(sample[key] or 0, v) end
    end
    sample.sync = mp.get_property_native("display-sync-active", sample.sync)
    sample.hz = mp.get_property_number("display-fps", sample.hz)
    sample.vsync_ratio = mp.get_property_number("vsync-ratio", sample.vsync_ratio)
    sample.interop = mp.get_property("hwdec-interop", sample.interop)
end)

mp.register_event("end-file", function(event)
    sample.reason = event.reason
    sample.expected = os.getenv("EYELINUX_DECODER")
    sample.complete = event.reason == "eof" and sample.observations >= 2
        and sample.last_time >= 11.9 and sample.last_time <= 12.1
        and not sample.changed and sample.backend ~= nil and sample.backend == sample.expected
    io.stdout:write(utils.format_json(sample) .. "\n")
    io.stdout:flush()
end)
