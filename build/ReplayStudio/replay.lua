-- Studio is a temporary helper. The installer prepends a local cfg table.
-- Until a new, explicit handoff, do not query the game or record any data.
local UE = require("UEHelpers")
local function read(name)
    local f = io.open(cfg.folder .. name, "r")
    if not f then return end
    local s = f:read("l")
    f:close()
    return s
end
local function append(name, line)
    local f = assert(io.open(cfg.folder .. name, "a"))
    f:write(line, "\n")
    f:close()
end
local function valid(x) return x and x:IsValid() end
local function same(a,b) return valid(a) and valid(b) and a:GetAddress() == b:GetAddress() end
local function name(x) return x:GetFName():ToString() end
local function findReplay(knownPage)
    local pc = UE.GetPlayerController()
    if not valid(pc) then return end
    local w, car, cam = pc:GetWorld(), pc.Pawn, pc.PlayerCameraManager
    if not valid(w) or name(w) ~= cfg.world or not valid(car) or not same(car:GetWorld(),w)
       or not valid(cam) or not cam:IsA("/Script/acr.CarPlayerCameraManager")
       or not same(cam:GetCarAvatar(),car) or not valid(cam:GetCurrentCamera()) then return end
    local sys = StaticFindObject("/Script/Engine.Default__KismetSystemLibrary")
    local u = StaticFindObject("/Script/acr.Default__AcrUtilsFunctionLibrary")
    local lib = StaticFindObject("/Script/acr.Default__RaceEventUtilsFunctionLibrary")
    if not valid(sys) or sys:IsStandalone(pc) ~= true or not valid(u) or u:IsOnlineClient(pc) ~= false
       or not valid(lib) or lib:GetRaceEventConfigurationId(pc):ToString() ~= "DefaultFreePractice" then return end
    local settings, race = lib:GetRaceEventRaceSettingsComponent(pc), lib:GetRaceEvent(pc)
    if not valid(race) or not valid(settings) or settings.bTimeUploadAllowed ~= false
       or not settings:IsA("/Script/acr.RaceEventRaceSettingsFreePracticeComponent") then return end
    local m,c = u:GetReplayManager(pc), u:GetReplayController(pc)
    if not valid(m) or not valid(c) or not same(m:GetWorld(),w) or not same(c:GetWorld(),w)
       or not (m:IsPlaying(false) and c:IsPlaying()) then return end
    -- Check the same live page on every frame. Re-enumeration is only needed to attach.
    local pages = knownPage and {knownPage} or FindAllOf("AcrReplayPage") or {}
    for _,page in ipairs(pages) do
        if valid(page) and same(page:GetWorld(),w) and same(page:GetOwningPlayer(),pc)
           and same(page.ReplayController,c) and same(page.ReplayManager,m) then
            return {world=w, car=car, cam=cam, pc=pc, page=page, race=race, settings=settings, m=m, c=c}
        end
    end
end

local r, previous, source, mark, motion, limit, oldRate, client, command, state
local function selectCamera(test)
    for i=1,24 do
        local view = r.cam:GetCurrentCamera()
        if valid(view) and test(view) then return end
        r.cam:CycleCamera()
    end
    error("Requested camera unavailable")
end
local function release()
    motion, limit = nil,nil
    if previous then
        local p = previous
        previous = nil
        if valid(p.lens) and same(p.lens:GetOwner(),r.car) then
            p.lens:SetAbsolute(p.al,p.ar,p.as)
            p.lens:K2_SetRelativeLocationAndRotation(p.loc,p.rot,false,{},true)
            p.lens:SetFieldOfView(p.fov)
        end
    end
end
local function originalView()
    if valid(source) then
        local original = name(source)
        selectCamera(function(v)
            return same(v,source) or (original:match("^TvCamera%d*$") and name(v):match("^TvCamera%d*$"))
        end)
    end
end
local function restore()
    release()
    if not r or not valid(r.pc) or not same(r.pc:GetWorld(), r.world)
       or not same(r.pc.Pawn,r.car) or not same(r.pc.PlayerCameraManager,r.cam)
       or not valid(r.m) or not r.m:IsPlaying(false) then return end
    if oldRate then r.m:SetTimeMultiplier(oldRate) end
    originalView()
end
local function frame()
    local p = r.car:K2_GetActorLocation()
    local a = math.rad(r.car:K2_GetActorRotation().Yaw + 90)
    return {x=p.X,y=p.Y,z=p.Z,cos=math.cos(a),sin=math.sin(a)}
end
local function update(t)
    if not motion then return end
    local q, lens = motion, previous.lens
    assert(same(r.cam:GetCurrentCamera(),lens) and same(lens:GetOwner(),r.car),"Camera changed")
    local k = math.min(1,math.max(0,(t-q[1])/(q[2]-q[1])))
    k = k*k*(3-2*k)
    local function mix(i) return q[i] + k*(q[i+5]-q[i]) end
    local a = q.base or frame()
    local x,y,h = mix(4)*100,mix(5)*100,mix(6)*100
    local pos = {X=a.x+x*a.cos-y*a.sin,Y=a.y+x*a.sin+y*a.cos,Z=a.z+h}
    local p = r.car:K2_GetActorLocation()
    local dx,dy,dz = p.X-pos.X,p.Y-pos.Y,p.Z+75-pos.Z
    local rot = {Pitch=math.deg(math.atan(dz,math.sqrt(dx*dx+dy*dy))),
                 Yaw=math.deg(math.atan(dy,dx)),Roll=mix(8)}
    lens:K2_SetWorldLocationAndRotation(pos,rot,false,{},true)
    lens:SetFieldOfView(mix(7))
end

local function change(which,q)
    release()
    if which == "keep" then originalView() return end
    if which == "tv" then
        selectCamera(function(v) return name(v):match("^TvCamera%d*$") end)
    elseif which == "cockpit" then
        selectCamera(function(v) return name(v) == "FirstPerson" end)
    else
        assert((which=="follow" or which=="rail") and #q==13, "Invalid camera move")
        for _,i in ipairs({4,9}) do
            assert(math.abs(q[i])<=30 and math.abs(q[i+1])<=30 and q[i+2]>=.15 and q[i+2]<=40
                and q[i+3]>=15 and q[i+3]<=110 and math.abs(q[i+4])<=30, "Invalid framing")
        end
        if which=="rail" then q.base = assert(mark,"Set rail mark first") end
        local b = r.car.Bumper
        assert(valid(b) and same(b:GetOwner(),r.car),"External camera unavailable")
        selectCamera(function(v) return same(v,b) end)
        local p,a = b.RelativeLocation,b.RelativeRotation
        previous = {lens=b,al=b.bAbsoluteLocation,ar=b.bAbsoluteRotation,as=b.bAbsoluteScale,
                    loc={X=p.X,Y=p.Y,Z=p.Z},rot={Pitch=a.Pitch,Yaw=a.Yaw,Roll=a.Roll},fov=b.FieldOfView}
        b:SetAbsolute(true,true,b.bAbsoluteScale)
        motion=q
    end
    mark=nil
end

local consumed
local cue, tickAt, nextCheck, lastReport, lastPulse, pageCheck = nil,0,0,0,0,0
local function run()
    local now = os.clock()
    if os.time()>cfg.expires then return "expired" end
    if not client and now<nextCheck then return end
    nextCheck=now+.20
    local handoff = read("handoff")
    if not client then
        if not handoff or handoff==consumed or not handoff:match("^"..cfg.key.." %d+$") then return end
        local pulse=tonumber(read("heartbeat"))
        if not pulse or math.abs(pulse-os.time())>2 then return end
        client=handoff
        lastPulse=now
    end
    if handoff~=client then return "disarmed" end
    local pulse=tonumber(read("heartbeat"))
    if pulse and math.abs(pulse-os.time())<=2 then lastPulse=now end
    if now-lastPulse>3 then return "operator disconnected" end
    local found=findReplay(r and now<pageCheck and r.page)
    if now>=pageCheck then pageCheck=now+.20 end
    if not r then
        if not found then return end
        r=found
        source,oldRate = r.cam:GetCurrentCamera(),r.m:GetTimeMultiplier()
        state="ready"
        tickAt=client:match("(%d+)$")
        append("events.log","connected "..cfg.world)
    else
        assert(found, "Left offline replay")
        for k,v in pairs(r) do assert(same(v,found[k]), "Changed replay "..k) end
    end
    local t,total = r.m:GetTime(),r.m:GetMaxTime()
    assert(total>0 and t>=0 and t<=total+.1, "Invalid replay clock")
    local line=read("control")
    if line and line~="" and command~=line then
        local id,action,kind,tail=line:match("^(%d+) (%a+) (%a+)%s*(.*)$")
        assert(id, "Malformed control")
        command=line
        if action=="close" then return "closed" end
        if action=="pin" then
            local s=tonumber(tail)
            assert(s and s>=0 and s<total)
            release()
            r.m:SetTimeMultiplier(.001)
            r.c:GoToPercentage(s/total,false)
            state="pin"
        elseif action=="mark" then
            mark=frame()
            state="marked"
        elseif action=="cue" then
            local q={}
            for value in tail:gmatch("%S+") do q[#q+1]=assert(tonumber(value)) end
            assert((#q==3 or #q==13) and q[1]>=0 and q[2]>=q[1]+.24999
                and q[2]<total and q[3]>=.1 and q[3]<=2, "Invalid clock range")
            change(kind,q)
            cue=q
            r.m:SetTimeMultiplier(.001)
            r.c:GoToPercentage(q[1]/total,false)
            state="cued"
        elseif action=="roll" then
            assert(cue and state=="cued" and math.abs(t-cue[1])<.15 and not r.m:IsPaused(),"Check replay at cue")
            limit=cue[2]
            r.m:SetTimeMultiplier(cue[3])
            state="rolling"
        else error("Unknown command") end
        tickAt=id
        append("events.log",id.." "..state.." "..t)
        lastReport=-1
    end
    if limit and t>=limit then
        r.m:SetTimeMultiplier(.001)
        state,limit,lastReport="held",nil,-1
    end
    update(t)
    if now-lastReport>=.025 then
        local p,a=r.car:K2_GetActorLocation(),r.car:K2_GetActorRotation()
        local v=name(r.cam:GetCurrentCamera())
        append("clock.csv",string.format("%.6f,%d,%.6f,%.6f,%.5f,%d,%.2f,%.2f,%.2f,%.3f,%.3f,%.3f,%s,%s,%s",
            now,os.time(),t,total,r.m:GetTimeMultiplier(),r.m:IsPaused() and 1 or 0,
            p.X,p.Y,p.Z,a.Pitch,a.Yaw,a.Roll,v,tickAt,state))
        lastReport=now
    end
end

local function tick()
    local ok,result=pcall(run)
    if ok and not result then return false end
    local done,reason=pcall(restore)
    pcall(append,"events.log","stopped "..tostring(result)..(done and "" or (" restore failed "..tostring(reason))))
    if done and ok and result~="expired" then
        consumed,client=client,nil
        r,previous,source,oldRate,command,cue,mark,state=nil,nil,nil,nil,nil,nil,nil,nil
        return false
    end
    return true
end
if not pcall(LoopInGameThreadAfterFrames,1,tick) then LoopInGameThreadWithDelay(0,tick) end
