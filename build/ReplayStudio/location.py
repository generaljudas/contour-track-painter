"""Film scenery on a managed Forward road in a fresh offline grid replay."""
import json
import math
import subprocess
import time

import numpy as np

from capture import disk, finish
from recording import QUIET, installed, options
import inspect_stage as inspection
from route import reader

MOVES = ('glide', 'rise', 'orbit', 'pass')


def features(points, distances, gates, count=3):
    """Separate bends and crests using metres along the verified road."""
    marks = np.arange(gates[0]+45, gates[-1]-45, 5)
    if not len(marks):
        return [round(float(gates[-1]-gates[0])*.5, 2)]
    def line(delta):
        return np.column_stack([np.interp(marks+delta, distances, col) for col in points.T])
    a,b,c = line(-23),line(0),line(23)
    before,after = b-a,c-b
    turn = np.arccos(np.clip((before[:,:2]*after[:,:2]).sum(axis=1) /
                         np.maximum(1e-6,np.linalg.norm(before[:,:2],axis=1)*np.linalg.norm(after[:,:2],axis=1)), -1,1))
    skyline = np.abs(before[:,2]-after[:,2])
    picked = []
    for metric in (turn, skyline, turn + .15*skyline):
        for i in np.argsort(-metric,kind='stable'):
            if all(abs(marks[i]-s) > (gates[-1]-gates[0])*.21 for s in picked):
                picked.append(marks[i])
                break
        if len(picked)>=count:
            break
    return [round(float(s-gates[0]), 2) for s in sorted(picked)]


def paths(points, distances, gates, marks, moves, seconds=5):
    points,distances=np.asarray(points,float),np.asarray(distances,float)
    if (distances.ndim!=1 or points.shape!=(len(distances),3) or len(distances)<2
            or not np.isfinite(points).all() or not np.isfinite(distances).all()
            or not np.all(np.diff(distances)>0)
            or not distances[0]<=gates[0]<gates[-1]<=distances[-1]):
        raise ValueError('The road must cover both timing gates in order.')
    if not 2<=seconds<=10 or not moves or any(m not in MOVES for m in moves):
        raise ValueError('Choose a supported 2–10 second camera move.')
    length=float(gates[-1]-gates[0])
    marks=marks or features(points,distances,gates)
    if not 1<=len(marks)*len(moves)<=12 or any(not 0<=x<=length for x in marks):
        raise ValueError('Use up to twelve shots with marks between the timing gates.')

    def road(s):
        return np.array([np.interp(s,distances,col) for col in points.T])

    def axis(s):
        a=road(s+4)-road(s-4)
        if np.linalg.norm(a[:2])<1e-5:
            raise ValueError('The road has no clear direction at this camera.')
        return math.atan2(a[1],a[0])

    results=[]
    for mark in marks:
        s=gates[0]+mark
        theta=axis(s)
        hand=1 if math.remainder(axis(s+15)-axis(s-15),2*math.pi)>0 else -1
        normal=np.array([-math.sin(theta),math.cos(theta),0])
        for move in moves:
            samples=[]
            for u in np.linspace(0,1,round(seconds*30)+1):
                k=u*u*(3-2*u)
                center=road(s)
                if move=='orbit':
                    a=theta-hand*(.46+.85*k)
                    eye=center+np.array([22*math.cos(a),22*math.sin(a),12+5*k])
                    focus=center
                    lens=66-7*k
                elif move=='rise':
                    eye=road(s-12+9*u)-hand*normal*(1+7*k)
                    eye[2]+=2.8+21*k
                    focus=road(s+12+5*u)
                    lens=65+13*k
                elif move=='pass':
                    eye=center-hand*normal*6
                    eye[2]+=1.65
                    focus=road(s+28*(k-.5))
                    focus[2]+=.85
                    lens=63-6*math.sin(math.pi*u)
                else:
                    distance=min(85.,seconds*15.,distances[-1]-distances[0]-5)
                    if distance<=1:
                        raise ValueError('Road too short for a glide.')
                    start=max(distances[0],min(s-distance*.5, distances[-1]-distance-5))
                    position=start+distance*u
                    eye=road(position)
                    eye[2]+=2.25
                    focus=road(position+17)
                    focus[2]+=1.2
                    lens=76
                x,y,z=focus-eye
                pitch=math.degrees(math.atan2(z,math.hypot(x,y)))
                yaw=math.degrees(math.atan2(y,x))
                samples.append([*(eye*100),pitch,yaw,lens,0.])
            data=np.array(samples)
            # Unwrap before filtering so a turn through north cannot spin the lens.
            data[:,4]=np.degrees(np.unwrap(np.radians(data[:,4])))
            from scipy.ndimage import gaussian_filter1d
            data[:,:5]=gaussian_filter1d(data[:,:5],2.2,axis=0,mode='nearest')
            data[:,4]=(data[:,4]+180)%360-180
            if not np.isfinite(data).all():
                raise ValueError('No finite camera path at the requested mark.')
            poses=np.round(data,5).tolist()
            results.append(dict(metres=float(mark),view=move,pose=poses[0],move=poses))
    return results


class Motion:
    def __init__(self, ffmpeg, settings):
        self.ffmpeg, self.settings = ffmpeg, settings

    def configure(self, config, info):
        self.seconds=info['seconds']/info['rate']
        if not 2<=self.seconds<=40 or not 1<=len(info['shots'])<=12:
            raise ValueError('The requested shot batch exceeds the grid replay budget.')
        def pack(frames):
            return '{'+','.join('{'+','.join(f'{v:.6f}' for v in frame)+'}' for frame in frames)+'}'
        return config.replace('return {',f'return {{seconds={self.seconds:.7f},paths={{'+
                              ',\n'.join(pack(shot['move']) for shot in info['shots'])+'},',1)

    def take(self,n,shot,scripts,pid,hwnd,folder):
        name=f"{n:04}-{shot['view']}"
        output=folder/(name+'.mkv')
        disk(folder,self.settings.estimate(self.seconds))
        cmd = self.settings.command(self.ffmpeg, hwnd, output, self.seconds)
        start=time.monotonic()
        next_disk=start+1
        with (folder/(name+'.log')).open('xb') as log, (folder/(name+'.progress')).open('xb') as stats:
            video=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=stats,stderr=log,creationflags=QUIET)
            cue=None
            try:
                while True:
                    now=time.monotonic()
                    inspection.check_window(pid,hwnd)
                    if now>=next_disk:
                        disk(folder)
                        next_disk=now+1
                    if video.poll() is not None or now-start>self.seconds+10:
                        raise RuntimeError('The encoder or replay stopped during '+name)
                    if (folder/'STOP').exists():
                        raise InterruptedError('Stopped by operator. Partial takes retained.')
                    if not cue:
                        if now-start>6:
                            raise TimeoutError('The window encoder did not start.')
                        data=(folder/(name+'.progress')).read_text(encoding='ascii').splitlines()
                        times=[int(v.partition('=')[2]) for v in data if v.startswith('out_time_us=') and v[12:].isdigit()]
                        if times and times[-1]>=350000:
                            shot['estimated_head_s']=times[-1]/1e6
                            inspection.command(scripts,100000+n)
                            cue=now
                    else:
                        lines=(scripts/'progress.txt').read_text(encoding='utf8').splitlines()
                        if any(line.startswith('error ') or line=='stopped' for line in lines):
                            raise RuntimeError('Lost offline replay. Inspect progress.txt.')
                        if lines and lines[-1] in (f'end {n}',f'incomplete {n}'):
                            shot['streaming_interrupted']=lines[-1].startswith('incomplete')
                            time.sleep(.45)
                            break
                    time.sleep(.035)
            finally:
                def stop():
                    video.stdin.write(b'q\n')
                    video.stdin.flush()
                status=finish(video,stop)
                video.stdin.close()
        if status or not output.is_file() or not output.stat().st_size:
            raise RuntimeError('Check the encoder log for '+name)
        shot.update(file=output.name,bytes=output.stat().st_size)
        print(json.dumps(dict(take=name,metres=shot['metres'],streaming_interrupted=shot['streaming_interrupted'])),flush=True)


def run(args):
    if args.capture and (not args.quick_drive or not args.quick_drive.is_file()):
        raise ValueError('Choose the Quick Drive executable to start offline Free Practice.')
    if not .25<=args.rate<=1:
        raise ValueError('Choose a move speed of 0.25 to 1.')
    p=reader().RoadArchive(args.stage)
    p.verify_install(p.plan_id)
    rows,distances=p.road()
    shots=paths(rows[:,9],distances,p.gates,args.marks,args.moves,args.seconds)
    settings = options(args)
    info=dict(format='contour-location/1',stage=args.stage,plan=p.plan_id,title=p.audit['title'],
              level=p.audit['level'],length=float(p.gates[-1]-p.gates[0]),shots=shots,rate=args.rate,
              seconds=args.seconds,wetness_percent=100 if args.wet else 0, recording=vars(settings))
    args.out.mkdir(parents=True)
    inspection.publish(info,args.out)
    print(json.dumps(dict(folder=str(args.out),plan=p.plan_id,takes=len(shots),
                          marks=sorted({s['metres'] for s in shots}),speed_percent=100/args.rate)),flush=True)
    if args.capture:
        disk(args.out, len(shots)*settings.estimate(args.seconds/args.rate))
        ff = installed(args.ffmpeg, settings.encoder)
        if settings.encoder == 'amd':
            print(json.dumps(dict(probe=settings.probe(ff))), flush=True)
        driver = Motion(ff, settings)
        inspection.capture(info, p.mods.parents[2]/'Binaries'/'Win64',args.quick_drive.resolve(),args.out,
                           1.5,motion=driver)
