"""Plan locally by default. --capture starts and closes one offline ACR session."""
import argparse
import ctypes
from ctypes.wintypes import POINT, RECT
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab, ImageStat
from route import MAX_REVIEW, VIEWS, installed, reader
from gallery import build_label, publish

HERE = Path(__file__).resolve().parent
CAR = "SkodaFabiaRSRally2"
MAX_LIGHTING_VIEWS = MAX_REVIEW


def quick_drive(exe, level, action, *, wetness=0):
    if type(wetness) is not int or wetness not in (0, 100):
        raise ValueError("Use zero or 100 percent starting wetness.")
    variant = level + "FullForward"
    args = [str(exe), "-Action", action, "-Stage", variant, "-Car", CAR,
            "-Mode", "hotlap", "-TimeOfDay", "noon", "-Weather", "clear",
            "-Wetness", str(wetness), "-Snow", "0"]
    result = subprocess.run(args, cwd=exe.parent, capture_output=True, timeout=330)
    lines = result.stdout.decode("utf-8-sig").splitlines()
    if result.returncode or not lines:
        raise RuntimeError(f"Quick Drive failed. {lines[-1:]}")
    state = json.loads(lines[-1])
    if action == "Preview":
        wanted = dict(world=level, stage=variant, car=CAR, mode="hotlap", build="26756580",
                      start_minute=720, weather="clear", wetness_percent=wetness, snow_percent=0)
        if not state.get("adapter_ready") or not wanted.items() <= state["selection"].items():
            raise RuntimeError("Check the Quick Drive adapter, game build and stage selection.")
    elif state["state"] != "park" or level not in state["detail"]:
        raise RuntimeError("Quick Drive did not confirm service park.")


def running():
    cmd = "Get-Process -Name acr -ErrorAction SilentlyContinue | ForEach-Object {" \
          "[Console]::WriteLine(('{0}|{1}|{2}' -f $_.Id,$_.MainWindowHandle,$_.Path))}"
    output = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if output.stderr or output.returncode not in (0, 1):
        raise RuntimeError("Could not verify ACR process state.")
    return [row.split("|") for row in output.stdout.decode("mbcs").splitlines()]


def command(scripts, n):
    tmp = scripts / "next.tmp"
    tmp.write_text(str(n), encoding="ascii")
    for attempt in range(20):
        try:
            tmp.replace(scripts / "next.txt")
            return
        except PermissionError:  # Windows can hold the previous command open during a tick.
            if attempt == 19:
                raise
            time.sleep(0.01)


def recording_seconds(info):
    """Leave room for the opening fade, exposure adaptation and jumps."""
    if not info.get("lighting"):
        return 7
    count = len(info["shots"])
    if count > MAX_LIGHTING_VIEWS:
        raise ValueError(f"Use up to {MAX_LIGHTING_VIEWS} views for a lighting replay.")
    return 9 + math.ceil(4.3*count)


def config(info, settle):
    if not re.fullmatch(r"ContourLidar[0-9a-f]{12}", info["level"]):
        raise ValueError("Unexpected world ID.")
    lighting = info.get("lighting", False)
    record = recording_seconds(info)
    poses = ["{" + ",".join(f"{v:.6f}" for v in s["pose"]) + "}" for s in info["shots"]]
    return ('return {level="' + info["level"] + '",expires=' + str(int(time.time()) + 3600)
            + f",lighting={str(bool(lighting)).lower()},record={record},settle={settle:.3f},shots={{\n" + ",\n".join(poses) + "\n}}\n")


def wait_ready(scripts, n, seconds):
    deadline = time.monotonic() + seconds
    progress = scripts / "progress.txt"
    while time.monotonic() < deadline:
        lines = progress.read_bytes().decode("utf8", "replace").splitlines() if progress.exists() else []
        if any(line.startswith("error ") or line == "stopped" for line in lines):
            raise RuntimeError(str(lines[-3:]))
        if lines and lines[-1] == f"ready {n}":
            return lines[-2].split()[-1]
        time.sleep(0.07)
    raise TimeoutError(f"No settled camera at shot {n}. Last events {lines[-4:]}")


def window(bin_dir):
    processes = running()
    if len(processes) != 1:
        raise RuntimeError("Expected one ACR session.")
    pid, handle, path = processes[0]
    if not int(handle) or Path(path) != bin_dir / "acr.exe":
        raise RuntimeError("Could not verify the ACR window.")
    return int(pid), int(handle)


def check_window(pid, hwnd):
    owner = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
    if owner.value != pid or ctypes.windll.user32.IsIconic(hwnd):
        raise RuntimeError("ACR window changed or minimized.")


def client_frame(pid, hwnd):
    # Window-only GDI grabs can return the loading screen long after travel.
    user = ctypes.windll.user32
    for _ in range(40):
        check_window(pid, hwnd)
        if user.GetForegroundWindow() != hwnd:
            time.sleep(0.25)
            continue
        rect, point = RECT(), POINT()
        if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(point)):
            raise RuntimeError("Cannot locate the ACR client area.")
        bounds = (point.x, point.y, point.x + rect.right, point.y + rect.bottom)
        frame = ImageGrab.grab(bbox=bounds, all_screens=True).convert("RGB")
        if user.GetForegroundWindow() == hwnd and ImageStat.Stat(frame.convert("L")).stddev[0] > 10:
            return frame
        time.sleep(0.25)
    raise RuntimeError("No visible ACR frame. Keep the game in front.")


def game_frame(pid, hwnd):
    return client_frame(pid, hwnd)


def service_selection(frame):
    """Return the selected service tile on the tested 16:9 layout, or None."""
    import numpy as np
    w, h = frame.size
    if abs(w/h-16/9) > .025:
        return None
    rgb = np.asarray(frame)[int(.14*h):int(.18*h)]
    red = (rgb[:, :, 0] > 155) & (rgb[:, :, 1] < 70) & (rgb[:, :, 2] < 70)
    scores = [red[:, int(x*w):int((x+.19)*w)].mean() for x in (.07, .29, .51, .74)]
    return int(np.argmax(scores)) if max(scores) > .60 and sum(s > .25 for s in scores) == 1 else None


def start_session(pid, hwnd):
    """Run only after the adapter verified offline Free Practice and the stage."""
    user = ctypes.windll.user32
    previous = 4
    for _ in range(4):
        current = service_selection(client_frame(pid, hwnd))
        check_window(pid, hwnd)
        if user.GetForegroundWindow() != hwnd or current is None or current >= previous:
            print("Select Start Session manually. The highlight is unclear.", flush=True)
            return
        previous = current
        key, scan = (37, 0x14b) if current else (13, 0x1c)
        user.PostMessageW(hwnd, 0x100, key, (scan << 16) + 1)
        time.sleep(.12)
        user.PostMessageW(hwnd, 0x101, key, (scan << 16) + 0xC0000001)
        if current == 0:
            return
        time.sleep(.45)


def resume(info, folder):
    previous = json.loads((folder / "route.json").read_bytes())
    if previous.get("wetness_percent", 0) != info.get("wetness_percent", 0):
        raise ValueError("Starting wetness changed. Use a new output folder.")
    if previous.get("lighting", False) != info.get("lighting", False):
        raise ValueError("Exposure settling changed. Use the original lighting option.")
    # Older galleries have the verified plan ID but omit the writer versions.
    for key in ("forest_writer", "forest_terrain"):
        if key in info and key not in previous and info.get("plan"):
            previous[key] = info[key]
    if any(previous.get(k) != v for k, v in info.items() if k != "shots"):
        raise ValueError("Stage or installed build changed. Use a new output folder.")
    for i, (new, old) in enumerate(zip(info["shots"], previous["shots"], strict=True), 1):
        if any(old.get(k) != v for k, v in new.items()):
            raise ValueError("Camera plan changed. Use the original spacing and angles.")
        path = folder / f"{i:04}-{new['view']}.jpg"
        if "file" in old:
            if old["file"] != path.name or not path.is_file():
                raise ValueError(f"Missing photo {i} from the previous review.")
            new.update(file=path.name, instances=old["instances"])
        elif path.exists():
            raise FileExistsError(path)


def check_helper(folder, expected):
    """Leave altered scripts, extra files and redirected directories for their owner."""
    scripts = folder / "Scripts"
    for path, names in ((folder, {"enabled.txt", "Scripts"}),
                        (scripts, {"run.lua", "main.lua", "next.txt", "next.tmp", "progress.txt"})):
        if not os.path.lexists(path):
            continue
        if not path.is_dir() or path.is_symlink() or path.is_junction() or path.resolve() != path.absolute():
            raise RuntimeError(f"Unexpected helper path. Check {folder}.")
        for p in path.iterdir():
            if p.name not in names:
                raise RuntimeError(f"Unexpected file. Check {folder}.")
            if p != scripts:
                if (not p.is_file() or p.is_symlink() or p.stat().st_nlink != 1 or
                        (p in expected and p.read_bytes() != expected[p])):
                    raise RuntimeError(f"Helper changed. Check {folder}.")


def capture(info, bin_dir, exe, folder, settle):
    pending = [(n, shot) for n, shot in enumerate(info["shots"], 1) if "file" not in shot]
    if not pending:
        return
    if running():
        raise RuntimeError("Close ACR before launching a review.")
    mods = bin_dir / "ue4ss" / "Mods"
    helper = mods / "ContourStageInspection"
    scripts = helper / "Scripts"
    if not (mods / "CreatorRallySession" / "Scripts" / "main.lua").is_file():
        raise RuntimeError("Quick Drive helper missing.")
    wetness = info.get("wetness_percent", 0)
    quick_drive(exe, info["level"], "Preview", wetness=wetness)
    user = ctypes.windll.user32
    user.SetProcessDPIAware()
    owned = None
    if running():
        raise RuntimeError("ACR started during the preview.")
    if mods.resolve() != mods.absolute():
        raise ValueError("Check the helper folder. Redirects are unsupported.")
    helper.mkdir()
    expected = {helper / "enabled.txt": b""}
    try:
        scripts.mkdir()
        script = config(info, settle)
        expected[scripts / "run.lua"] = script.encode("ascii")
        expected[scripts / "main.lua"] = (HERE / "main.lua").read_bytes()
        for path in (scripts / "run.lua", scripts / "main.lua"):
            with path.open("xb") as stream:
                stream.write(expected[path])
        command(scripts, -1)  # Stay disarmed until Quick Drive confirms the session.
        (helper / "enabled.txt").touch(exist_ok=False)
        print("Opening offline Free Practice", flush=True)
        quick_drive(exe, info["level"], "Start", wetness=wetness)
        owned = window(bin_dir)
        pid, hwnd = owned
        print("Service park confirmed", flush=True)
        first = pending[0][0]
        command(scripts, first)
        time.sleep(2)
        check_window(pid, hwnd)
        start_session(pid, hwnd)
        initial_timeout = 150 + max(0, recording_seconds(info)-52)
        for n, shot in pending:
            if n != first:
                command(scripts, n)
            shot["instances"] = wait_ready(scripts, n, initial_timeout if n == first else 47 + settle)
            check_window(pid, hwnd)
            image = game_frame(pid, hwnd)
            if image.width < 640:
                raise RuntimeError("Game window is too small.")
            name = f"{n:04}-{shot['view']}.jpg"
            image.save(folder / name, quality=94, subsampling=0)
            shot["file"] = name
            print(f"{n}/{len(info['shots'])}  {shot['metres']:.1f} m  {shot['view']}", flush=True)
            publish(info, folder)
    finally:
        if (scripts / "next.txt").exists():
            try:
                check_helper(helper, expected)
                command(scripts, 0)
            except (RuntimeError, OSError) as err:
                print(f"Could not request camera restoration. {err}")
        if owned:
            time.sleep(0.35)
            owner = ctypes.c_ulong()
            user.GetWindowThreadProcessId(owned[1], ctypes.byref(owner))
            if owner.value == owned[0]:
                user.PostMessageW(owned[1], 0x10, 0, 0)  # WM_CLOSE, never force exit
            for _ in range(20):
                if not running():
                    break
                time.sleep(0.6)
        if running():
            raise RuntimeError(f"Close ACR before removing the temporary helper in {helper}.")
        check_helper(helper, expected)
        (helper / "enabled.txt").unlink(missing_ok=True)
        if (scripts / "progress.txt").exists():
            try:
                with (folder / "progress.txt").open("ab") as log:
                    log.write((scripts / "progress.txt").read_bytes())
            except OSError as err:
                print(f"Could not save the replay log. {err}")
        for name in ("run.lua", "main.lua", "next.txt", "next.tmp", "progress.txt"):
            (scripts / name).unlink(missing_ok=True)
        if scripts.exists():
            scripts.rmdir()
        helper.rmdir()


def choose(args):
    roads = reader().list_roads(inspection=True)
    if not roads:
        raise RuntimeError("No supported installations in this Contour workspace.")
    for i, road in enumerate(roads, 1):
        print(f"{i:2}. {road['title']}   {road['length']/1000:.2f} km   {road['stage']}")
    if not args.choose:
        return
    if not (args.only or args.desert or args.repeat):
        print("\nStart and finish are always included.")
    number = input("Stage number (Enter to cancel)  ").strip()
    if not number:
        return
    if not number.isdecimal() or not 1 <= int(number) <= len(roads):
        raise ValueError("Choose a listed stage number.")
    args.stage = roads[int(number)-1]["stage"]
    if args.desert or args.repeat:
        return
    if not args.only:
        args.step = float(input("Photo spacing in metres [250]  ") or 250)
    modes = {"1": ["road"], "2": ["wide"], "3": ["gravel"], "4": ["wide", "gravel"],
             "5": ["road", "gravel"], "6": ["driver"], "7": ["driver", "ridge"]}
    print("1 Road and verges    2 Wide    3 Gravel    4 Wide and gravel    5 Road and gravel")
    print("6 Driver    7 Driver and ridge")
    mode = input("View [5]  ") or "5"
    if mode not in modes:
        raise ValueError("Choose a view from 1 to 7.")
    args.views = modes[mode]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", help="Omit to list compatible installations")
    parser.add_argument("--step", type=float, default=250)
    marks = parser.add_mutually_exclusive_group()
    marks.add_argument("--extra", nargs="+", type=float, default=[])
    marks.add_argument("--only", nargs="+", type=float, help="Capture only these timing distances in metres")
    marks.add_argument("--desert", action="store_true", help="Check wear, shoulders, cuts and a four-way ridge")
    marks.add_argument("--repeat", type=Path, help=f"Revisit up to {MAX_REVIEW} views from a previous route.json")
    parser.add_argument("--views", nargs="+", choices=VIEWS)
    parser.add_argument("--settle", type=float, default=0.95)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--quick-drive", type=Path)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--wet", action="store_true", help="Start at 100 percent wetness in clear weather")
    parser.add_argument("--lighting", action="store_true", help=f"Allow real-time exposure settling for up to {MAX_LIGHTING_VIEWS} views")
    parser.add_argument("--resume", action="store_true", help="Continue a matching partial review in --out")
    parser.add_argument("--choose", action="store_true", help="Select a stage and views interactively")
    args = parser.parse_args()
    if not args.stage:
        choose(args)
        if not args.stage:
            return
    if not 0.25 <= args.settle <= 15:
        parser.error("Use 0.25 to 15 seconds of settling.")
    if args.capture and (not args.quick_drive or not args.quick_drive.is_file() or not args.stage):
        parser.error("Capture requires a stage and --quick-drive pointing to Quick Drive.exe.")
    if (args.desert or args.repeat) and args.views:
        parser.error("The desert and repeat options already define camera angles.")
    previous = json.loads(args.repeat.read_bytes()) if args.repeat else None
    if previous is not None:
        args.wet = args.wet or previous.get("wetness_percent") == 100
        args.lighting = args.lighting or bool(previous.get("lighting"))
    options = {"desert": True} if args.desert else {"repeat": previous} if previous is not None else {}
    info, bin_dir = installed(args.stage, args.step, args.views or ["road"], args.only or args.extra, **options)
    if args.only:
        selected = set(args.only)
        info["shots"] = [s for s in info["shots"] if s["metres"] in selected]
    if args.wet:
        info.update(wetness_percent=100, note="ACR replay · Clear noon · 100% starting wetness · No snow")
    if args.lighting:
        info["lighting"] = True
        if len(info["shots"]) > MAX_LIGHTING_VIEWS:
            parser.error(f"Use at most {MAX_LIGHTING_VIEWS} views for the lighting replay.")
    folder = args.out or Path.home() / "Downloads" / (args.stage + time.strftime("-%Y%m%d-%H%M%S"))
    if args.resume:
        if not args.out or not args.capture:
            parser.error("--resume requires --capture and the original --out folder.")
        resume(info, folder)
    else:
        folder.mkdir(parents=True)
    print(f"{info['title']}   {len(info['shots'])} shots   {folder}", flush=True)
    print(build_label(info), flush=True)
    publish(info, folder)
    if args.capture:
        capture(info, bin_dir, args.quick_drive.resolve(), folder, args.settle)
        if args.choose:
            os.startfile(folder / "index.html")


if __name__ == "__main__":
    main()
