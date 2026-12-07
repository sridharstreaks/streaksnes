-- Read the active pattern tables and palette, and gather observed RAM use.
local frame, inputIndex, mask, control = 0, 1, 0, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local debug, ppu = emu.memType.nesDebug, emu.memType.nesPpuMemory
local touched, shadows = {}, {}
local pc, priorLoad, loaded = -1, nil, nil

local function touch(address)
    local at = address & 0x7ff
    if at < 256 then touched[at] = true end
end
emu.addMemoryCallback(touch, emu.callbackType.read, 0, 0x1fff)
emu.addMemoryCallback(touch, emu.callbackType.write, 0, 0x1fff)
emu.addMemoryCallback(function(_, page)
    if page < 0x20 and page & 7 == 0 then
        for at = 0, 255 do touched[at] = true end
    end
end, emu.callbackType.write, 0x4014)

emu.addMemoryCallback(function(address, opcode)
    priorLoad, loaded, pc = loaded, nil, address
    if opcode == 0xa5 or opcode == 0xad then
        local size = opcode == 0xa5 and 2 or 3
        local operand = size == 2 and emu.read(address + 1, debug) or emu.read16(address + 1, debug)
        if operand < 0x2000 then
            loaded = {address + size, operand & 0x7ff, emu.read(operand, debug)}
        end
    end
end, emu.callbackType.exec, 0x8000, 0xffff)
local function clearLoad() priorLoad, loaded = nil, nil end
emu.addEventCallback(clearLoad, emu.eventType.nmi)
emu.addEventCallback(clearLoad, emu.eventType.irq)
emu.addMemoryCallback(function(address, value)
    if address & 7 ~= 0 then return end
    control = value
    if priorLoad and priorLoad[1] == pc and priorLoad[3] == value and emu.read(pc, debug) == 0x8d then
        local key = priorLoad[2] * 256 + value
        shadows[key] = (shadows[key] or 0) + 1
    end
end, emu.callbackType.write, 0x2000, 0x3fff)

emu.addEventCallback(function()
    while inputs[inputIndex] and inputs[inputIndex][1] <= frame do
        mask = inputs[inputIndex][2]
        inputIndex = inputIndex + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do pad[name] = (mask & (1 << (bit - 1))) ~= 0 end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

local function dump(first, last, kind)
    local result = {}
    for address = first, last do result[#result + 1] = string.format("%02x", emu.read(address, kind)) end
    return table.concat(result)
end
emu.addEventCallback(function()
    frame = frame + 1
    if frame ~= lastFrame then return end
    local use = {}
    for address = 0, 255 do use[address + 1] = touched[address] and "1" or "0" end
    print(string.format("PROFILE state %02x %s %s %s %s", control,
          dump(0, 31, emu.memType.nesPaletteRam), dump(0, 0x1fff, ppu),
          dump(0x2000, 0x2fff, ppu), table.concat(use)))
    for key, count in pairs(shadows) do
        print(string.format("PROFILE shadow %d %d %d", key // 256, key & 0xff, count))
    end
    emu.stop(0)
end, emu.eventType.endFrame)
