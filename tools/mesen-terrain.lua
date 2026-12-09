-- Configuration comes from forge.terrain. All emulator hooks are read-only.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local ppu = emu.memType.nesPpuMemory
local cpu, prg = emu.memType.nesMemory, emu.memType.nesPrgRom
local instruction, changedCount, activeWindows = -1, 0, 0
local changed, current, evidence = {}, {}, {}
local pending, pendingActive = {}, false
local tracked, capped = 0, 0

local function recordWindow(window, active)
    local index = active and 1 or 2
    for key in pairs(window) do
        local stats = evidence[key]
        stats[index] = stats[index] + 1
    end
end

if rankReads then
    emu.addMemoryCallback(function(address)
        instruction = address
    end, emu.callbackType.exec, 0, 0xffff)

    emu.addMemoryCallback(function(address)
        if frame + 1 < firstFrame or (address >= instruction and address < instruction + 3) then return end
        local data = emu.convertAddress(address, cpu)
        if data.memType ~= prg or instruction < 0 then return end
        local reader = emu.convertAddress(instruction, cpu)
        if reader.memType ~= prg then return end
        local key = reader.address * prgSize + data.address
        if not evidence[key] then
            if tracked == pairLimit then
                capped = 1
                return
            end
            evidence[key] = {0, 0}
            tracked = tracked + 1
        end
        current[key] = true
    end, emu.callbackType.read, 0x8000, 0xffff)

    emu.addMemoryCallback(function(address, value)
        if frame + 1 < firstFrame or (address & 0x3ff) >= 960 or changed[address] then return end
        if emu.read(address, ppu) ~= value then
            changed[address] = true
            changedCount = changedCount + 1
        end
    end, emu.callbackType.write, 0x2000, 0x2fff, emu.cpuType.nes, ppu)
end

emu.addEventCallback(function()
    while inputs[inputIndex] and inputs[inputIndex][1] <= frame do
        mask = inputs[inputIndex][2]
        inputIndex = inputIndex + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do
        pad[name] = (mask & (1 << (bit - 1))) ~= 0
    end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
    frame = frame + 1
    if frame < firstFrame then return end
    if frame ~= lastFrame and (frame - firstFrame + 1) % windowSize ~= 0 then return end
    if rankReads then
        local active = changedCount >= minChanges
        if active then activeWindows = activeWindows + 1 end
        -- A loader can queue a VRAM update in RAM for the following window.
        recordWindow(pending, pendingActive or active)
        pending, pendingActive = current, active
        print(string.format("TERRAIN window %d %d", frame, changedCount))
        current, changed, changedCount = {}, {}, 0
    else
        local cells = {}
        for page = 0x2000, 0x2c00, 0x400 do
            for address = page, page + 959 do
                cells[#cells + 1] = string.format("%02x", emu.read(address, ppu))
            end
        end
        print("TERRAIN tiles " .. frame .. " " .. table.concat(cells))
    end
    if frame ~= lastFrame then return end
    if rankReads then
        recordWindow(pending, pendingActive)
        local cdl = emu.getCdlData(prg)
        for key, stats in pairs(evidence) do
            local address = key % prgSize
            -- Mesen marks executed opcodes and their operands with CDL bit 0.
            if stats[1] > 0 and (cdl[address] & 1) == 0 then
                print(string.format("TERRAIN read %d %d %d %d", key // prgSize, address, stats[1], stats[2]))
            end
        end
    end
    print(string.format("TERRAIN complete %d %d %d", frame, activeWindows, capped))
    emu.stop(0)
end, emu.eventType.endFrame)
