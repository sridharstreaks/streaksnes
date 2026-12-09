-- Inputs and limits are validated and supplied by forge.mesen.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local readCount, writeCount = 0, 0
local romType, cpuType = emu.memType.nesPrgRom, emu.memType.nesMemory
local history, nextRead, historySize = {}, 1, 0
local depth = writeCapture and writeCapture[3] or 0
local lookback = writeCapture and writeCapture[4] or 0
local instructionPc

local function cpuPosition(pc)
    local source = emu.convertAddress(pc, cpuType)
    return pc, source.memType == romType and source.address or -1
end

if writeCapture then
    emu.addMemoryCallback(function(address)
        if frame + 1 >= firstFrame - lookback and writeCount < writeCapture[2] then
            instructionPc = address
        end
    end, emu.callbackType.exec, 0, 0xffff)
end

if capture or depth > 0 then
    emu.addMemoryCallback(function(address, value)
        local eventFrame = frame + 1
        if eventFrame < firstFrame - lookback or frame >= lastFrame then return end
        local keepContext = depth > 0 and writeCount < writeCapture[2]
        local checkSpan = capture and eventFrame >= firstFrame
        if not keepContext and not checkSpan then return end
        local source = emu.convertAddress(address, cpuType)
        if source.memType ~= romType then return end
        local inSpan = checkSpan and source.address >= capture[1] and source.address < capture[1] + capture[2]
        if inSpan then readCount = readCount + 1 end
        local emitRead = inSpan and readCount <= capture[3]
        if not keepContext and not emitRead then return end
        if emitRead then
            local pc, offset = cpuPosition(emu.getState()["cpu.pc"])
            print(string.format("SNT read %d %d %d %d %d %d", eventFrame, source.address, address, value, pc, offset))
        end
        if keepContext and instructionPc then
            local pc, offset = cpuPosition(instructionPc)
            history[nextRead] = {eventFrame, source.address, address, value, pc, offset}
            nextRead = nextRead % depth + 1
            historySize = math.min(historySize + 1, depth)
        end
    end, emu.callbackType.read, 0x8000, 0xffff)
end

if writeCapture then
    local addresses, limit = table.unpack(writeCapture)
    local function watchWrite(address, value)
        local eventFrame = frame + 1
        if eventFrame < firstFrame or frame >= lastFrame then return end
        local old = emu.read(address, emu.memType.nesDebug)
        if old == value then return end
        writeCount = writeCount + 1
        if writeCount > limit then return end
        local context = {}
        for i = historySize, 1, -1 do
            local read = history[(nextRead - i - 1) % depth + 1]
            if read[1] >= eventFrame - lookback then
                context[#context + 1] = read
            end
        end
        local pc, offset = cpuPosition(instructionPc or emu.getState()["cpu.pc"])
        print(string.format("SNT write %d %d %d %d %d %d %d", eventFrame, address, old, value, pc, offset, #context))
        for _, read in ipairs(context) do print("SNT context_read " .. table.concat(read, " ")) end
    end
    -- CPU RAM is mirrored every $0800. The report uses the canonical address.
    for _, address in ipairs(addresses) do
        for mirror = 0, 0x1800, 0x800 do
            emu.addMemoryCallback(function(cpuAddress, value)
                watchWrite(cpuAddress & 0x7ff, value)
            end, emu.callbackType.write, address + mirror)
        end
    end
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
    if frame < firstFrame or frame > lastFrame then return end
    if frame == firstFrame or frame == lastFrame or (frame - firstFrame) % sampleEvery == 0 then
        local values = {frame}
        for _, address in ipairs(watches) do
            values[#values + 1] = emu.read(address, emu.memType.nesDebug)
        end
        print("SNT sample " .. table.concat(values, " "))
    end
    if frame ~= lastFrame then return end

    local romType = emu.memType.nesPrgRom
    local ok, reads = pcall(emu.getAccessCounters, romType, emu.counterType.readCount)
    local execs
    if ok then
        execs = emu.getAccessCounters(romType, emu.counterType.execCount)
    else
        reads = emu.getAccessCounters(emu.counterType.readCount, romType)
        execs = emu.getAccessCounters(emu.counterType.execCount, romType)
    end
    local length = #reads + 1
    local function emit(first, finish, mode)
        if mode ~= 0 then print(string.format("SNT prg %d %d %d", first, finish - first, mode)) end
    end
    local first, last = 0, 0
    for i = 0, length - 1 do
        local mode = (reads[i] > 0 and 1 or 0) | (execs[i] > 0 and 2 or 0)
        if mode ~= last then
            emit(first, i, last)
            first, last = i, mode
        end
    end
    emit(first, length, last)
    if capture then print("SNT read_count " .. readCount) end
    if writeCapture then print("SNT write_count " .. writeCount) end
    print("SNT complete " .. length)
    emu.stop(0)
end, emu.eventType.endFrame)

emu.addEventCallback(function()
    if frame == firstFrame - 1 then emu.resetAccessCounters() end
end, emu.eventType.startFrame)
