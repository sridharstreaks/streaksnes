-- Inspect code/data flags for a physical span from power-on.
local frame, nextInput, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
emu.addEventCallback(function()
    while inputs[nextInput] and inputs[nextInput][1] <= frame do
        mask = inputs[nextInput][2]
        nextInput = nextInput + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do
        pad[name] = (mask & (1 << (bit - 1))) ~= 0
    end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
    frame = frame + 1
    if frame ~= lastFrame then return end
    local cdl = emu.getCdlData(emu.memType.nesPrgRom)
    local values = {}
    for offset = firstOffset, firstOffset + length - 1 do
        values[#values + 1] = string.format("%02x", cdl[offset])
    end
    print("CDL " .. table.concat(values))
    emu.stop(0)
end, emu.eventType.endFrame)
