-- Capture full CPU RAM only at named replay samples.
local frame, nextInput, nextSample, mask = 0, 1, 1, 0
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
    if frame ~= sampleFrames[nextSample] then return end
    local values = {}
    for address = 0, 0x7ff do
        values[#values + 1] = string.format("%02x", emu.read(address, emu.memType.nesInternalRam))
    end
    local cart = {}
    if cartridgeRam then
        for address = 0x6000, 0x7fff do
            local mapped = emu.convertAddress(address, emu.memType.nesMemory)
            local kind = mapped and mapped.memType
            if mapped and (kind == emu.memType.nesWorkRam or kind == emu.memType.nesSaveRam) and mapped.address >= 0 then
                cart[#cart + 1] = string.format("%02x", emu.read(mapped.address, kind))
            else
                cart[#cart + 1] = "xx"
            end
        end
    end
    print("RAM " .. frame .. " " .. table.concat(values) .. (cartridgeRam and " " .. table.concat(cart) or ""))
    nextSample = nextSample + 1
    if nextSample > #sampleFrames then emu.stop(0) end
end, emu.eventType.endFrame)
