-- Collect executed calls and observed memory ownership during a bounded replay.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local cpu, debug, prg = emu.memType.nesMemory, emu.memType.nesDebug, emu.memType.nesPrgRom
local calls, pending, returning = {}, nil, nil
local reads, writes, changes, reports = {}, {}, {}, {}
local reportCount, stateCount, transferCount, capped = 0, 0, 0, false
local states, transfers, transfer = {}, {}, nil

local function boundedAdd(records, key, row, count)
    if records[key] then return count end
    if count >= limit then capped = true; return count end
    records[key] = row
    return count + 1
end
local watched = {}
for _, address in ipairs(watches) do watched[address] = true end

local function offset(address)
    local result = emu.convertAddress(address, cpu)
    return result.memType == prg and result.address or -1
end

local function callState(address, at)
    local mode, shift, wram, select = -1, -1, -1, -1
    if mapper == 1 or mapper == 4 then
        local current = emu.getState()
        if mapper == 1 then
            local prgMode, slot = current["mapper.prgMode"], current["mapper.slotSelect"]
            if type(prgMode) == "boolean" and type(slot) == "boolean" then
                mode = (prgMode and 2 or 0) | (slot and 1 or 0)
            end
            shift = current["mapper.shiftCount"] or -1
            if type(current["mapper.wramDisable"]) == "boolean" then
                wram = current["mapper.wramDisable"] and 1 or 0
            end
        else
            select = current["mapper.reg8000"] or -1
        end
    end
    local row = {address, at, offset(0x8000), offset(0xa000), offset(0xc000), offset(0xe000),
                 mode, shift, wram, select}
    local key = table.concat(row, ":")
    row[11], row[12], row[13] = frame + 1, frame + 1, 0
    stateCount = boundedAdd(states, key, row, stateCount)
    local entry = states[key]
    if entry then
        entry[12] = frame + 1
        entry[13] = entry[13] + 1
    end
end

local function capture()
    return frame + 1 >= firstFrame and frame < lastFrame
end

local function save(call)
    if not call or (siteFilter >= 0 and call.pc ~= siteFilter)
            or (siteFilter < 0 and call.ppu == 0 and call.ram == 0) then return end
    local key = table.concat({call.pc, call.at, call.target, call.destination}, ":")
    local entry = reports[key]
    if not entry then
        if reportCount == limit then capped = true; return end
        entry = {call.pc, call.at, call.target, call.destination, call.frame, frame + 1, 0, 0, 0}
        reports[key] = entry
        reportCount = reportCount + 1
    end
    entry[6] = frame + 1
    entry[7] = entry[7] + 1
    entry[8] = math.max(entry[8], call.ppu)
    entry[9] = math.max(entry[9], call.ram)
end

emu.addMemoryCallback(function(address, value)
    if not capture() then return end
    if transfer then
        local dest = offset(address)
        if dest >= 0 then
            local row = {transfer[1], transfer[2], transfer[3], address, dest, transfer[4]}
            local key = table.concat({table.unpack(row, 1, 5)}, ":")
            transferCount = boundedAdd(transfers, key, row, transferCount)
        end
        transfer = nil
    end
    if returning then
        if address == returning.pc + 3 and offset(address) == returning.at + 3 then save(returning) end
        returning = nil
    end
    if pending then
        if address == pending.target then
            pending.destination = offset(address)
            calls[#calls + 1] = pending
        end
        pending = nil
    end
    if value == 0x20 and address <= 0xfffc then
        local at = offset(address)
        if at >= 0 and offset(address + 2) == at + 2 then
            if siteFilter < 0 or address == siteFilter then callState(address, at) end
            pending = {pc = address, at = at, target = emu.read16(address + 1, debug),
                       frame = frame + 1, ppu = 0, ram = 0}
        else
            pending = {pc = address, at = -1, target = emu.read16(address + 1, debug),
                       frame = frame + 1, ppu = 0, ram = 0}
        end
    elseif (siteFilter < 0 or address == siteFilter) and (value == 0x4c or value == 0x6c) then
        local at = offset(address)
        if at >= 0 and address <= 0xfffd and offset(address + 2) == at + 2 then
            if address == siteFilter then callState(address, at) end
            transfer = {value, address, at, frame + 1}
        end
    elseif value == 0x60 then
        local at = offset(address)
        if (siteFilter < 0 or address == siteFilter) and at >= 0 then
            if address == siteFilter then callState(address, at) end
            transfer = {value, address, at, frame + 1}
        end
        local call = calls[#calls]
        if call and not call.interrupt then
            calls[#calls] = nil
            if call.at >= 0 and call.destination >= 0 then returning = call end
        end
    elseif value == 0x40 then
        while #calls > 0 do
            local call = table.remove(calls)
            if call.interrupt then break end
        end
    end
end, emu.callbackType.exec, 0, 0xffff)

local function interrupt()
    if capture() then
        pending, returning, transfer = nil, nil, nil
        calls[#calls + 1] = {interrupt = true}
    end
end
emu.addEventCallback(interrupt, emu.eventType.nmi)
emu.addEventCallback(interrupt, emu.eventType.irq)

local function signal(name)
    for i = #calls, 1, -1 do
        local call = calls[i]
        if call.interrupt then break end
        call[name] = call[name] + 1
    end
end

emu.addMemoryCallback(function(address)
    if capture() then reads[address & 0x7ff] = true end
end, emu.callbackType.read, 0, 0x1fff)

emu.addMemoryCallback(function(address, value)
    if not capture() then return end
    local canonical = address & 0x7ff
    writes[canonical] = true
    if watched[canonical] and value ~= emu.read(canonical, debug) then
        changes[canonical] = (changes[canonical] or 0) + 1
        signal("ram")
    end
end, emu.callbackType.write, 0, 0x1fff)

emu.addMemoryCallback(function(address)
    if capture() and address & 7 == 7 then signal("ppu") end
end, emu.callbackType.write, 0x2000, 0x3fff)

emu.addMemoryCallback(function(_, value)
    if capture() and value < 0x20 then
        local start = (value & 7) * 256
        for address = start, start + 255 do reads[address] = true end
    end
end, emu.callbackType.write, 0x4014)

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
    if frame == firstFrame or frame == lastFrame or (frame - firstFrame) % 8 == 0 then
        print(string.format("HOST windows %d %d %d %d %d", frame,
              offset(0x8000), offset(0xa000), offset(0xc000), offset(0xe000)))
    end
    if frame ~= lastFrame then return end
    local ram = {}
    for address = 0, 0x7ff do
        ram[#ram + 1] = (reads[address] and 1 or 0) + (writes[address] and 2 or 0)
    end
    print("HOST ram " .. table.concat(ram))
    for address, count in pairs(changes) do print(string.format("HOST change %d %d", address, count)) end
    for _, row in pairs(states) do print("HOST state " .. table.concat(row, " ")) end
    for _, row in pairs(transfers) do print("HOST transfer " .. table.concat(row, " ")) end
    for _, entry in pairs(reports) do print("HOST call " .. table.concat(entry, " ")) end
    print(string.format("HOST complete %d %d", frame, capped and 1 or 0))
    emu.stop(0)
end, emu.eventType.endFrame)
