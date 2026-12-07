-- Poke one physical instruction on one cold-boot replay, then sample independent state.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local old, unmapped = nil, false
local cpu, prg = emu.memType.nesMemory, emu.memType.nesPrgRom

local function location(address)
    if address < 0x800 then return emu.memType.nesInternalRam, address end
    local mapped = emu.convertAddress(address, cpu)
    if mapped and (mapped.memType == emu.memType.nesWorkRam or mapped.memType == emu.memType.nesSaveRam)
            and mapped.address >= 0 then return mapped.memType, mapped.address end
    return nil
end

emu.addMemoryCallback(function(address)
    if frame + 1 ~= triggerFrame or old or unmapped then return end
    local mapped = emu.convertAddress(address, cpu)
    if not mapped or mapped.memType ~= prg or mapped.address ~= siteOffset then return end
    local locations = {}
    for i, at in ipairs(candidate) do
        locations[i] = {location(at)}
        if not locations[i][1] then unmapped = true; return end
    end
    old = {}
    for i, target in ipairs(locations) do
        old[i] = string.format("%02x", emu.read(target[2], target[1]))
        if values[i] then emu.write(target[2], values[i], target[1]) end
    end
end, emu.callbackType.exec, site)

emu.addEventCallback(function()
    while inputs[inputIndex] and inputs[inputIndex][1] <= frame do
        mask = inputs[inputIndex][2]
        inputIndex = inputIndex + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do pad[name] = (mask & (1 << (bit - 1))) ~= 0 end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
    frame = frame + 1
    if frame ~= lastFrame then return end
    if not old then
        print(unmapped and "LEVEL unmapped" or "LEVEL missed")
    else
        local hash = 0xcbf29ce484222325
        for _, pixel in ipairs(emu.getScreenBuffer()) do hash = (hash ~ pixel) * 0x100000001b3 end
        local observed = {}
        for i, address in ipairs(watches) do
            local kind, offset = location(address)
            observed[i] = kind and string.format("%02x", emu.read(offset, kind)) or "xx"
        end
        print(string.format("LEVEL done %s %s %016x", table.concat(old), table.concat(observed), hash))
    end
    emu.stop(0)
end, emu.eventType.endFrame)
