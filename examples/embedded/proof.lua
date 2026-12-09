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
    for _, pair in ipairs(checks[frame] or {}) do
        local address, expected = pair[1], pair[2]
        local actual = emu.read(address, emu.memType.nesInternalRam)
        if actual ~= expected then
            print(string.format("PROOF fail frame %d RAM $%04x expected $%02x, got $%02x",
                frame, address, expected, actual))
            emu.stop(0)
            return
        end
    end
    if checks[frame] then print("PROOF checked " .. frame) end
    if screens[frame] then
        local pixels = emu.getScreenBuffer()
        for first = 1, #pixels, 256 do
            local row = {}
            for i = first, math.min(first + 255, #pixels) do
                row[#row + 1] = string.format("%08x", pixels[i] & 0xffffffff)
            end
            print("PROOF row " .. frame .. " " .. table.concat(row))
        end
    end
    if frame == lastFrame then emu.stop(0) end
end, emu.eventType.endFrame)
