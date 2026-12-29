"""Recording presets shared by the desktop, replay controller and location camera."""
import math
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

PROFILES = {'edit': ('ultrafast', 11), 'compact': ('veryfast', 18), 'proof': ('ultrafast', 22)}
AMD_QP = {'edit': 14, 'compact': 22, 'proof': 27}
HEIGHTS = (720, 1080, 1440, 2160)
CAPS = (30, 60, 90, 120, 144)
BACKENDS = {'x264': 'libx264', 'amd': 'h264_amf'}
QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
SIGNAL = 'setparams=range=limited:colorspace=bt709:color_primaries=bt709:color_trc=bt709'


@dataclass(frozen=True)
class Settings:
    profile: str = 'edit'
    height: int = 1080
    encoder: str = 'x264'
    capture_fps: int = 120

    def __post_init__(self):
        if (self.profile not in PROFILES or type(self.height) is not int or self.height not in HEIGHTS
                or self.encoder not in BACKENDS or type(self.capture_fps) is not int or self.capture_fps not in CAPS):
            raise ValueError('Choose a supported encoder, quality, size and frame limit.')

    @property
    def size(self):
        return self.height * 16 // 9, self.height

    def estimate(self, seconds):
        # Reservation, not an enforced bitrate. Check remaining space during the roll as well.
        mb_frame = {'edit': .9, 'compact': .52, 'proof': .4}[self.profile]
        return math.ceil((seconds + 5) * mb_frame * self.capture_fps * 1e6 * (self.height / 1080)**2)

    def options(self, prefix=''):
        if self.encoder == 'amd':
            # Keep the BGRA texture on D3D11. Tag the converted YUV range explicitly.
            p = AMD_QP[self.profile]
            chain = SIGNAL
            codec = ['-c:v', 'h264_amf', '-usage', 'lowlatency', '-profile:v', 'high',
                     '-quality', 'quality', '-rc', 'cqp', '-qp_i', str(p-2), '-qp_p', str(p),
                     '-vbaq', '0', '-bf', '0', '-async_depth', '1']
        else:
            preset, crf = PROFILES[self.profile]
            chain = ('hwdownload,format=bgra,scale=out_color_matrix=bt709:out_range=tv,'
                     'format=yuv420p,' + SIGNAL)
            codec = ['-c:v', 'libx264', '-threads', '5', '-preset', preset, '-crf', str(crf),
                     '-tune', 'zerolatency']
        return ['-filter_threads', '2', '-vf', prefix + chain, '-colorspace', 'bt709',
                '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', '-an',
                *codec, '-g', '30', '-fps_mode', 'vfr', '-enc_time_base', '1:1000']

    def command(self, ffmpeg, hwnd, path, duration):
        if type(hwnd) is not int or hwnd <= 0:
            raise ValueError('Choose a verified game window.')
        w, h = self.size
        src = (f'gfxcapture=hwnd={hwnd}:capture_cursor=0:max_framerate={self.capture_fps}:'
               f'resize_mode=scale_aspect:width={w}:height={h}')
        return [str(ffmpeg), '-hide_banner', '-n', '-loglevel', 'warning', '-nostats',
                '-stats_period', '0.08', '-progress', 'pipe:1', '-f', 'lavfi', '-i', src,
                *self.options(), '-t', str(math.ceil(duration + 12)), str(path)]


    def probe(self, ffmpeg):
        """Try the complete encoder chain using generated D3D11 textures, never a real window."""
        import av
        w, h = self.size
        rate = self.capture_fps
        # Intentional uneven timestamps catch a silently imposed constant frame rate.
        ticks = [i for i in range(50) if i % 10 != 3]
        prefix = "select='not(eq(mod(n,10),3))',format=bgra,hwupload,"
        cmd = [str(ffmpeg), '-hide_banner', '-n', '-nostdin', '-loglevel', 'error',
               '-init_hw_device', 'd3d11va=gpu', '-filter_hw_device', 'gpu',
               '-f', 'lavfi', '-i', f'testsrc2=size={w}x{h}:rate={rate}',
               *self.options(prefix), '-frames:v', str(len(ticks))]
        with tempfile.TemporaryDirectory(prefix='contour-encoder-') as tmp:
            dest = Path(tmp) / 'pattern.mkv'
            space = shutil.disk_usage(tmp)
            if space.free - 256_000_000 < max(2e9, space.total*.10):
                raise OSError('The temporary volume needs room for a short encoder check and 10% free space.')
            begin = time.monotonic()
            test = subprocess.run([*cmd, str(dest)], creationflags=QUIET, capture_output=True, check=False, timeout=30)
            elapsed = time.monotonic() - begin
            if test.returncode or not dest.is_file() or not dest.stat().st_size:
                advice = ('Choose Software or check AMD driver and FFmpeg support.' if self.encoder == 'amd'
                          else 'Check D3D11 and FFmpeg support.')
                raise RuntimeError('Encoder test failed. ' + advice + ' ' +
                                   test.stderr.decode('utf8', 'replace')[:300].strip())
            with av.open(str(dest)) as clip:
                stream = clip.streams.video[0]
                if (stream.codec_context.has_b_frames or stream.codec_context.name != 'h264'
                        or clip.streams.audio or (stream.width, stream.height) != self.size):
                    raise ValueError('Unexpected codec, picture size, reordering or sound in the test.')
                stream.codec_context.thread_count = 2
                times = []
                for f in clip.decode(stream):
                    if f.format.name != 'yuv420p':
                        raise ValueError('Unexpected pixel format in the encoder test.')
                    if (f.color_range, f.colorspace, f.color_primaries, f.color_trc) != (1, 1, 1, 1):
                        raise ValueError('Encoder did not preserve limited-range BT.709. Check encoder and settings.')
                    if f.pts is None:
                        raise ValueError('Missing timestamp in the encoder test.')
                    times.append(float(f.pts * f.time_base))
        error = max((abs(t-i/rate)*1000 for i, t in zip(ticks, times)), default=math.inf)
        if len(times) != len(ticks) or error > .51:
            raise ValueError('Variable timestamps failed the encoder test. Try another encoder or frame limit.')
        return {'encoder': self.encoder, 'codec': BACKENDS[self.encoder], 'profile': self.profile,
                'size': list(self.size), 'capture_fps': rate, 'frames': len(times), 'max_miss_ms': round(error, 4),
                'test_seconds': round(elapsed, 3), 'signal': 'BT.709 limited', 'generated': True}


def arguments(parser, *, inherit=False):
    parser.add_argument('--encoder', choices=BACKENDS, default=None if inherit else 'x264', help='Use amd for a tested D3D11/AMF path.')
    parser.add_argument('--capture-fps', type=int, choices=CAPS, default=None if inherit else 120,
                        help='Maximum recording cadence. Source frames retain variable timestamps.')
    parser.add_argument('--profile', choices=PROFILES, default=None if inherit else 'edit')
    parser.add_argument('--height', type=int, choices=HEIGHTS, default=None if inherit else 1080)


def from_plan(data):
    if not isinstance(data, dict) or set(data) != set(asdict(Settings())):
        raise ValueError('Check the encoder, profile, height and frame limit in the plan.')
    return Settings(**data)


def options(args, data=None):
    saved = from_plan(data['recording']) if isinstance(data, dict) and 'recording' in data else Settings()
    return Settings(**{key: value if getattr(args, key) is None else getattr(args, key)
                       for key, value in asdict(saved).items()})


def installed(executable, backend='x264'):
    path = shutil.which(str(executable))
    if not path:
        raise FileNotFoundError('Choose a trusted FFmpeg build with gfxcapture and libx264.')
    path = Path(path).resolve()
    for option, needed in (('-filters', 'gfxcapture'), ('-encoders', BACKENDS[backend])):
        result = subprocess.run([path, '-hide_banner', option], capture_output=True, check=False, timeout=10, creationflags=QUIET)
        if result.returncode or needed.encode() not in result.stdout:
            raise ValueError('Missing FFmpeg support for ' + needed)
    return path
