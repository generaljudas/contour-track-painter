-- Temporary offline inspector. Ownership and expiry are specific to one launch.
local UE = require("UEHelpers")
local dir = debug.getinfo(1,"S").source:match("^@(.*[/\\])")
local cfg = dofile(dir.."run.lua")
local function valid(x) return x and x:IsValid() end
local function same(a,b) return valid(a) and valid(b) and a:GetAddress()==b:GetAddress() end
local function report(line)
    print("[Stage inspection] "..line.."\n")
    local f = assert(io.open(dir.."progress.txt","a"))
    f:write(line,"\n")
    f:close()
end

local actor, source, saved, session
local function restore()
    if valid(source) then source:DisableStreamingSource() end
    if valid(actor) then actor:K2_DestroyActor() end
    if saved and valid(saved.b) and same(saved.b:GetOwner(),saved.car) then
        local b = saved.b
        b:SetAbsolute(saved.al,saved.ar,saved.as)
        b:K2_SetRelativeLocationAndRotation(saved.pos,saved.rot,false,{},true)
        b:SetFieldOfView(saved.fov)
        if valid(saved.cam) and same(saved.cam:GetCurrentCamera(),b) then
            for i=1,24 do
                if same(saved.cam:GetCurrentCamera(),saved.original) then break end
                saved.cam:CycleCamera()
            end
        end
    end
end

local function practice()
    local pc = UE.GetPlayerController()
    if not valid(pc) then return end
    local w = pc:GetWorld()
    if not valid(w) or w:GetFName():ToString() ~= cfg.level then return end
    local sys = StaticFindObject("/Script/Engine.Default__KismetSystemLibrary")
    local u = StaticFindObject("/Script/acr.Default__AcrUtilsFunctionLibrary")
    local lib = StaticFindObject("/Script/acr.Default__RaceEventUtilsFunctionLibrary")
    if not valid(sys) or sys:IsStandalone(pc) ~= true or not valid(u)
        or u:IsOnlineClient(pc) ~= false or not valid(lib) or not valid(lib:GetRaceEvent(pc))
        or lib:GetRaceEventConfigurationId(pc):ToString() ~= "DefaultFreePractice" then return end
    local settings = lib:GetRaceEventRaceSettingsComponent(pc)
    if not valid(settings) or not settings:IsA("/Script/acr.RaceEventRaceSettingsFreePracticeComponent")
        or settings.bTimeUploadAllowed ~= false then return end
    local cam, car = pc.PlayerCameraManager, pc.Pawn
    if not valid(cam) or not cam:IsA("/Script/acr.CarPlayerCameraManager")
        or not valid(car) or not same(cam:GetCarAvatar(),car)
        or not same(car:GetWorld(),w) or not valid(car.Bumper) then return end
    local m,c = u:GetReplayManager(pc),u:GetReplayController(pc)
    if not valid(m) or not valid(c) or not same(m:GetWorld(),w) or not same(c:GetWorld(),w) then return end
    return w,car,cam,m,c
end

local function streaming(w,pos,rot)
    if not actor then
        actor = w:SpawnActor(StaticFindObject("/Script/Engine.CameraActor"),pos,rot)
        assert(valid(actor) and same(actor:GetWorld(),w),"No streaming anchor")
        local class = StaticFindObject("/Script/Engine.WorldPartitionStreamingSourceComponent")
        assert(valid(class),"World Partition streaming source unavailable")
        local identity = {Translation={X=0,Y=0,Z=0},Rotation={X=0,Y=0,Z=0,W=1},Scale3D={X=1,Y=1,Z=1}}
        source = actor:AddComponentByClass(class,false,identity,false)
        assert(valid(source),"Cannot create streaming source")
        source:EnableStreamingSource()
        report("source enabled")
    end
    actor:K2_SetActorLocationAndRotation(pos,rot,false,{},true)
end

-- Check a world-space sphere against the resident instanced components.
-- A hit means nearby instances exist. It cannot prove which pixels are visible.
local function nearby(w,pos)
    local components = FindAllOf("HierarchicalInstancedStaticMeshComponent") or {}
    for _,mesh in ipairs(components) do
        if valid(mesh) and same(mesh:GetWorld(),w) and mesh:IsVisible() then
            local hits = mesh:GetInstancesOverlappingSphere(pos,2500,true)
            if #hits > 0 then return "present" end
        end
    end
    return "none"
end

local function acquire(cam,car)
    local b = car.Bumper
    local original = cam:GetCurrentCamera()
    for i=1,24 do
        if same(cam:GetCurrentCamera(),b) then break end
        cam:CycleCamera()
    end
    assert(same(cam:GetCurrentCamera(),b),"External camera unavailable")
    local p,r = b.RelativeLocation,b.RelativeRotation
    saved = {b=b,car=car,cam=cam,original=original,al=b.bAbsoluteLocation,ar=b.bAbsoluteRotation,
             as=b.bAbsoluteScale,pos={X=p.X,Y=p.Y,Z=p.Z},rot={Pitch=r.Pitch,Yaw=r.Yaw,Roll=r.Roll},
             fov=b.FieldOfView}
    b:SetAbsolute(true,true,b.bAbsoluteScale)
end

-- A film request follows a normal settled view. Keep still inspection unchanged.
local began, wrapped, streamingLost
local function sample(path, phase)
    local u = phase*(#path-1)
    local i = math.min(#path-1, math.floor(u)+1)
    local a,b,p = path[i],path[i+1],{}
    for j=1,7 do
        local d = b[j]-a[j]
        if j==5 then d=(d+180)%360-180 end
        p[j] = a[j]+(u-i+1)*d
    end
    return p
end

local logAt, start, request, loop, pause, index, moved, stable, announced
local function tick()
    if os.time() > cfg.expires then error("Expired inspection") end
    local file = io.open(dir.."next.txt","r")
    -- The Windows rename can briefly conflict with opening the command file.
    -- Only an explicit zero ends the run. A missed read retries next tick.
    if not file then return end
    local n = file:read("n")
    file:close()
    if not n or n == -1 then return end
    if n == 0 then return true end
    local film = cfg.paths and n>100000
    if film then n=n-100000 end
    local shot = assert(cfg.shots[n],"Bad station")
    local w,car,cam,m,c = practice()
    if not w then assert(not request,"Left offline practice") return end
    if session then assert(same(w,session),"World changed") end
    local now = os.clock()
    start = start or now
    if not request then
        -- The optional lighting review spends real replay time at each station.
        local record = cfg.paths and 36 or cfg.lighting and 52 or 7
        if now-start<record or m:GetMaxTime()<record or m:IsPlaying(true) or c:IsPlaying() then return end
        request,session = now,w
        report("recorded")
        c:StopRecording()
        c:StartReplay()
        return
    end
    if not m:IsPlaying(false) then
        assert(not saved,"Playback stopped")
        if now-request>1.7 and not loop and not m:IsPlaying(true) then
            loop = now
            m:StartReplay(true)
        end
        return
    end
    if not pause then
        if c:IsPlaying() then c:GoToPercentage(0.15,false) end
        m:SetTimeMultiplier(1.0)
        pause = now
        return
    end
    -- A paused world stops updating the partition. Let the grid fade finish
    -- at normal speed before slowing playback for the stationary survey.
    if now-pause < 1.6 then return end
    if not saved then
        m:SetTimeMultiplier(0.005)
        acquire(cam,car)
    end
    assert(same(car,saved.car) and same(cam:GetCurrentCamera(),saved.b),"Replay camera changed")
    if film then
        assert(index==n and announced,"Move was not settled")
        if not began then
            began=now
            m:SetTimeMultiplier(.04)
            report("begin "..n)
        end
        local phase = math.min(1,(now-began)/cfg.seconds)
        shot = sample(cfg.paths[n],phase)
        if phase>=1 and not wrapped then
            wrapped=true
            m:SetTimeMultiplier(.005)
            report((streamingLost and "incomplete " or "end ")..n)
        end
    end
    local pos = {X=shot[1],Y=shot[2],Z=shot[3]}
    local rot = {Pitch=shot[4],Yaw=shot[5],Roll=shot[7] or 0}
    if film and not wrapped then
        actor:K2_SetActorLocationAndRotation(pos,rot,false,{},true)
        if not source:IsStreamingCompleted() then streamingLost=true end
    end
    if n ~= index then
        streaming(w,pos,rot)
        local a = actor:K2_GetActorLocation()
        assert((a.X-pos.X)^2+(a.Y-pos.Y)^2+(a.Z-pos.Z)^2 < 100,"Streaming anchor did not move")
        began,wrapped,streamingLost=nil,nil,nil
        moved,index,stable,announced = now,n,nil,false
        report("moving "..n)
    end
    saved.b:K2_SetWorldLocationAndRotation(pos,rot,false,{},true)
    saved.b:SetFieldOfView(shot[6])
    if announced then return end
    local p = cam:GetCameraLocation()
    local aligned = (p.X-pos.X)^2+(p.Y-pos.Y)^2+(p.Z-pos.Z)^2 < 100
    local loaded = source:IsStreamingCompleted()
    if now-moved>3 and now>(logAt or 0) then
        report("wait "..n.." aligned="..tostring(aligned).." loaded="..tostring(loaded)
               .." position="..p.X.." "..p.Y.." "..p.Z)
        logAt = now+3
    end
    if now-moved<0.25 or not aligned or (not loaded and now-moved<40) then
        if cfg.lighting and stable then m:SetTimeMultiplier(0.005) end
        stable = nil
        return
    end
    if cfg.lighting and not stable then m:SetTimeMultiplier(1.0) end
    stable = stable or now
    if cfg.lighting and now-stable>=3.6 then m:SetTimeMultiplier(0.005) end
    if now-stable >= (cfg.lighting and math.max(3.6,cfg.settle) or cfg.settle) then
        local ok,result = pcall(nearby,w,pos)
        if not ok then result = "unknown" end
        if not loaded then result="incomplete" end
        report("instances "..n.." "..result)
        report("ready "..n)
        announced = true
    end
end

local stopped = false
local function run()
    if stopped then return true end
    local ok,done = pcall(tick)
    if not ok or done then
        stopped = true
        local restored,err = pcall(restore)
        if not ok then report("error "..tostring(done)) end
        if not restored then report("error "..tostring(err)) end
        report("stopped")
        return true
    end
    return false
end
if not cfg.paths or not pcall(LoopInGameThreadAfterFrames,1,run) then
    LoopInGameThreadWithDelay(cfg.paths and 0 or 40,run)
end
report("waiting")
