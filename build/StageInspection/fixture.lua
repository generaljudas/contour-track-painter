-- Synthetic UE4SS objects. No game, player input or native modules.
local now, manager, position = 0, false, nil
local function yes() return true end
local function noop() end
local function obj(t)
    t.IsValid = yes
    t.GetAddress = function() return t end
    return t
end
local world = obj{GetFName=function() return {ToString=function() return "ContourLidar000000000001" end} end}
local function getWorld() return world end
local source = obj{EnableStreamingSource=noop,DisableStreamingSource=function() disabled=true end,
                   IsStreamingCompleted=function() return loaded end}
spawned = 0
world.SpawnActor = function()
    spawned = spawned+1
    return obj{GetWorld=getWorld,AddComponentByClass=function() return source end,
               K2_SetActorLocationAndRotation=function(_,p) anchor=p end,
               K2_GetActorLocation=function() return anchor end,
               K2_DestroyActor=function() destroyed=true end}
end
local car = obj{GetWorld=getWorld}
car.Bumper = obj{RelativeLocation={},RelativeRotation={},SetAbsolute=noop,SetFieldOfView=noop,
                 GetOwner=function() return car end,
                 K2_SetWorldLocationAndRotation=function(_,p) position=p end,
                 K2_SetRelativeLocationAndRotation=function() restored=true end}
local cam = obj{IsA=yes,GetCarAvatar=function() return car end,GetCurrentCamera=function() return car.Bumper end,
                GetCameraLocation=function() return position end}
local pc = obj{GetWorld=getWorld,Pawn=car,PlayerCameraManager=cam}
local m = obj{GetWorld=getWorld,IsPlaying=function() return manager end,GetMaxTime=function() return duration or 9 end,
              StartReplay=function() manager=true end, SetTimeMultiplier=function(_,value) rate=value end}
local c = obj{GetWorld=getWorld,IsPlaying=function() return false end,StopRecording=noop,
              StartReplay=function() started=true end}
online,uploads = true,false
function StaticFindObject()
    return obj{IsStandalone=yes,IsOnlineClient=function() return online end,
               GetRaceEvent=function() return obj{} end,
               GetRaceEventConfigurationId=function() return {ToString=function() return "DefaultFreePractice" end} end,
               GetRaceEventRaceSettingsComponent=function() return obj{IsA=yes,bTimeUploadAllowed=uploads} end,
               GetReplayManager=function() return m end,GetReplayController=function() return c end}
end
function FindAllOf()
    return {obj{GetWorld=getWorld,IsVisible=yes,GetInstancesOverlappingSphere=function() return {7} end}}
end
package.loaded.UEHelpers = {GetPlayerController=function() return pc end}
os.clock = function() return now end
function LoopInGameThreadWithDelay(_,tick)
    function step(t) now=t return tick() end
end
