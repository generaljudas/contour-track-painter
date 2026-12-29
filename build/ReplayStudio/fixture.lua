-- Synthetic in-memory Free Practice replay. No game or UE4SS required.
now=0
epoch=10000
os.clock=function() return now end
os.time=function() return epoch+math.floor(now) end
local serial=0
function object(fields)
    local o=fields or {}
    serial=serial+1
    local id=serial
    function o:IsValid() return not self.dead end
    function o:GetAddress() return id end
    function o:GetWorld() return world end
    function o:IsA() return true end
    function o:GetFName() return {ToString=function() return self.name end} end
    return o
end
world=object{name="DemoWorld"}
race=object()
settings=object{bTimeUploadAllowed=false}
car=object()
function car:K2_GetActorLocation() return {X=clock*100,Y=0,Z=200} end
function car:K2_GetActorRotation() return {Pitch=1,Yaw=-90,Roll=0} end
lens=object{name="Bumper",bAbsoluteLocation=false,bAbsoluteRotation=false,bAbsoluteScale=false,
    RelativeLocation={X=0,Y=1,Z=2},RelativeRotation={Pitch=0,Yaw=90,Roll=0},FieldOfView=76}
car.Bumper=lens
function lens:GetOwner()return car end
function lens:SetAbsolute(a,b,c)self.bAbsoluteLocation=a self.bAbsoluteRotation=b self.bAbsoluteScale=c end
function lens:K2_SetWorldLocationAndRotation(p,r)self.pos=p self.rot=r end
function lens:K2_SetRelativeLocationAndRotation(p,r)self.RelativeLocation=p self.RelativeRotation=r end
function lens:SetFieldOfView(f)self.FieldOfView=f end
cam=object{i=1,views={object{name="TvCamera32"},object{name="FirstPerson"},lens}}
function cam:GetCarAvatar()return car end
function cam:GetCurrentCamera()return self.views[self.i] end
function cam:CycleCamera()self.i=(self.i%#self.views)+1 end
clock=2
speed=1
active=true
manager=object()
function manager:GetTime()return clock end
function manager:GetMaxTime()return 70 end
function manager:IsPlaying()return active end
function manager:IsPaused()return false end
function manager:GetTimeMultiplier()return speed end
function manager:SetTimeMultiplier(v)speed=v end
control=object()
function control:GoToPercentage(v)clock=v*70 end
function control:IsPlaying()return active end
pc=object{PlayerCameraManager=cam,Pawn=car}
page=object{ReplayManager=manager,ReplayController=control}
function page:GetOwningPlayer()return pc end
finds=0
package.preload.UEHelpers=function()
    return {GetPlayerController=function() finds=finds+1 return pc end}
end
standalone=true
online=false
mode="DefaultFreePractice"
api=object()
function api:IsStandalone()return standalone end
function api:IsOnlineClient()return online end
function api:GetRaceEvent()return race end
function api:GetRaceEventRaceSettingsComponent()return settings end
function api:GetRaceEventConfigurationId()return {ToString=function()return mode end} end
function api:GetReplayManager()return manager end
function api:GetReplayController()return control end
function StaticFindObject()return api end
function FindAllOf(class)assert(class=="AcrReplayPage")return {page} end
function LoopInGameThreadAfterFrames(n,fn)assert(n==1) callback=fn end
function advance(amount)
    now=now+amount
    clock=clock+speed*amount
    return callback()
end
