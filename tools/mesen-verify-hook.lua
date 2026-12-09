-- Compare controller-identical frame output and ordered video register writes.
local frame, nextInput, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local cpu, prg = emu.memType.nesMemory, emu.memType.nesPrgRom
local seed, prime = 0xcbf29ce484222325, 0x100000001b3
local writeHash, writes, hits, scenes, frameHits = seed, 0, 0, 0, 0

local function active()
    return frame + 1 >= firstFrame and frame < lastFrame
end

local function physical(cpuAddress)
    local result = emu.convertAddress(cpuAddress, cpu)
    return result.memType == prg and result.address or -1
end

local function watch(address, value)
    if active() then
        writeHash = (writeHash ~ ((address << 8) | value)) * prime
        writes = writes + 1
    end
end

emu.addMemoryCallback(function(address, value)
    watch(0x2000 | (address & 7), value)
end, emu.callbackType.write, 0x2000, 0x3fff)
emu.addMemoryCallback(watch, emu.callbackType.write, 0x4014)
emu.addMemoryCallback(function(address)
    if active() and physical(address) == siteOffset then hits, frameHits = hits + 1, frameHits + 1 end
end, emu.callbackType.exec, site)
if sceneOffset >= 0 then
    emu.addMemoryCallback(function(address)
        if active() and physical(address) == sceneOffset then scenes = scenes + 1 end
    end, emu.callbackType.exec, sceneAddress)
end

emu.addEventCallback(function()
    while inputs[nextInput] and inputs[nextInput][1] <= frame do
        mask = inputs[nextInput][2]
        nextInput = nextInput + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do pad[name] = (mask & (1 << (bit - 1))) ~= 0 end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
    frame = frame + 1
    if frame < firstFrame or frame > lastFrame then return end
    local pixels = emu.getScreenBuffer()
    if #pixels ~= 256 * 240 then error("Unexpected framebuffer size") end
    local video = seed
    for _, pixel in ipairs(pixels) do video = (video ~ pixel) * prime end
    local ram = {}
    for i, at in ipairs(watches) do ram[i] = string.format("%02x", emu.read(at, emu.memType.nesInternalRam)) end
    print(string.format("HOOK frame %d %016x %016x %d %d %s", frame, video, writeHash, writes, frameHits,
                       #ram == 0 and "-" or table.concat(ram)))
    writeHash, writes, frameHits = seed, 0, 0
    if frame == lastFrame then
        print(string.format("HOOK complete %d %d", hits, scenes))
        emu.stop(0)
    end
end, emu.eventType.endFrame)
