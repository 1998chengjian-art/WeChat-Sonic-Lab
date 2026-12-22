"""Export an entire local recording as a silent MP4, at original speed or within five minutes."""
from contextlib import contextmanager
from decimal import Decimal, ROUND_CEILING
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = ROOT / 'private' / 'desktop-recordings'
TARGET = Decimal('299')


def playback_speed(seconds):
    duration = Decimal(str(seconds))
    if not duration.is_finite() or duration <= 0:
        raise ValueError('无法确定原片时长。')
    for speed in (Decimal(1), Decimal('1.25'), Decimal('1.5')):
        if duration <= TARGET * speed:
            return speed
    return (duration / TARGET).quantize(Decimal('.001'), rounding=ROUND_CEILING).normalize()


def source_file(text, recordings=RECORDINGS):
    text = text.strip()
    if text:
        # Terminal escapes spaces when a Finder item is dropped into a prompt.
        path = Path(text).expanduser()
        if not path.is_file():
            parts = shlex.split(text)
            if len(parts) != 1:
                raise ValueError('请一次只拖入一个视频。')
            path = Path(parts[0]).expanduser()
    else:
        finished = [p for p in recordings.glob('*/original.mov')
                    if not p.parent.is_symlink() and not p.is_symlink()
                    and p.is_file() and p.stat().st_size]
        if not finished:
            raise ValueError('没有已完成的录屏。请先停止录制，或拖入一个本机视频。')
        path = max(finished, key=lambda p: p.stat().st_mtime_ns)
    if not path.is_file() or path.suffix.lower() not in {'.mov', '.mp4', '.m4v', '.mkv', '.webm'}:
        raise ValueError('请选择本机的 MOV、MP4、M4V、MKV 或 WebM 视频文件。')
    return path.resolve()


def installed(name):
    found = shutil.which(name)
    if found:
        return found
    for folder in ('/opt/homebrew/bin', '/usr/local/bin'):
        path = Path(folder) / name
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)


@contextmanager
def binaries():
    encoder = installed('ffmpeg')
    if not encoder:
        try:
            import imageio_ffmpeg
            encoder = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise RuntimeError('本机缺少 ffmpeg，请安装支持 libx264 的版本。') from None
    probe = installed('ffprobe')
    if probe:
        yield encoder, probe
        return
    # This isolated Mac lab bundles JavaCV's ffprobe and its dynamic libraries.
    # Keep extraction temporary and independent of all other app installations.
    arch = 'macosx-' + platform.machine()
    archives = sorted((ROOT / 'lab' / 'debug-libs').glob(f'ffmpeg-*-{arch}.jar'))
    if platform.system() != 'Darwin' or not archives:
        raise RuntimeError('本机缺少 ffprobe，无法校验导出结果。')
    with tempfile.TemporaryDirectory() as temp:
        prefix = f'org/bytedeco/ffmpeg/{arch}/'
        with zipfile.ZipFile(archives[-1]) as bundle:
            for entry in bundle.namelist():
                name = Path(entry).name
                if entry == prefix + name and (name == 'ffprobe' or
                        (name.startswith(('libav', 'libsw')) and name.endswith('.dylib'))):
                    (Path(temp) / name).write_bytes(bundle.read(entry))
        probe = Path(temp) / 'ffprobe'
        probe.chmod(0o700)
        yield encoder, str(probe)


def inspect(probe, path, *, exported=False, full_length=False):
    result = subprocess.run([probe, '-v', 'error', '-protocol_whitelist', 'file',
        '-show_entries', 'stream=codec_type,codec_name,duration,pix_fmt:format=duration',
        '-of', 'json', str(path)], check=True, capture_output=True, timeout=60)
    data = json.loads(result.stdout)
    tracks = data.get('streams', [])
    videos = [s for s in tracks if s['codec_type'] == 'video']
    if not videos:
        raise ValueError('没有可用的视频轨道。')
    track = videos[0]
    container = data.get('format', {}).get('duration')
    duration = Decimal(track.get('duration') or container or '0')
    if not duration.is_finite() or duration <= 0:
        raise ValueError('视频时长无效，请等待录屏完成。')
    if exported:
        if len(tracks) != 1 or track['codec_name'] != 'h264' or track.get('pix_fmt') != 'yuv420p':
            raise ValueError('导出轨道检查未通过，必须只有一条 H.264 视频轨。')
        if not container or Decimal(container) <= 0 or (
                not full_length and max(Decimal(container), duration) > 300):
            raise ValueError('导出时长检查未通过。')
    return duration


def export(source, encoder, probe, *, full_length=False):
    before = source.stat()
    duration = inspect(probe, source)
    speed = Decimal(1) if full_length else playback_speed(duration)
    factor = format(speed, 'f')
    print(f'原片 {duration:.2f} 秒，全程 {factor} 倍速，无声。正在导出，请稍候。', flush=True)
    # Sample the entire source on a regular time grid, then present the same
    # samples at 30 fps. This also handles variable-rate screen captures.
    filters = (f'setpts=PTS-STARTPTS,fps=30/{factor},settb=1/30,setpts=N,'
               "scale=w='min(iw,1920)':h='min(ih,1080)':force_original_aspect_ratio=decrease:"
               'force_divisible_by=2:flags=lanczos')
    with tempfile.TemporaryDirectory(dir=source.parent, prefix='.export-') as temp:
        staged = Path(temp) / 'demo.mp4'
        # A real-time Studio export keeps the source frames and their timing.
        pacing = ['-fps_mode', 'passthrough'] if full_length else ['-vf', filters, '-r', '30']
        subprocess.run([encoder, '-nostdin', '-hide_banner', '-loglevel', 'error', '-stats',
            '-n', '-xerror', '-protocol_whitelist', 'file', '-i', str(source),
            '-map', '0:V:0', '-map_metadata', '-1', '-map_chapters', '-1', '-an', '-sn', '-dn',
            *pacing, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(staged)], check=True)
        actual = inspect(probe, staged, exported=True, full_length=full_length)
        if abs(actual - duration / speed) > Decimal('.15'):
            raise ValueError('导出时长与全片变速结果不符，请检查原片。')
        after = source.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError('原片仍在变化，请停止录屏后重试。')
        # A new directory per export prevents overwriting the original or earlier backups.
        folder = Path(tempfile.mkdtemp(dir=source.parent, prefix='演示导出-'))
        output = folder / (f'{source.stem}-完整实录.mp4' if full_length else f'Sonic-Demo-{factor}x.mp4')
        note = folder / '播放说明.txt'
        note.write_text(f'原片 {duration:.2f} 秒。全程 {factor} 倍速，导出 {actual:.2f} 秒。'
                        '视频已去除音轨，保留完整画面和时间范围。\n'
                        f'Full recording at {factor}x speed. No audio. '
                        f'Original {duration:.2f} s, exported {actual:.2f} s.\n', encoding='utf-8')
        staged.replace(output)
    print(f'校验通过，{actual:.2f} 秒，H.264，零音轨。\n视频　{output}\n说明　{note}')
    return output


def main(args):
    if len(args) > 1:
        raise ValueError('请一次只选一个视频。')
    text = args[0] if args else input('拖入一个本机视频并回车，或直接回车使用最新已完成的双机录屏。\n')
    source = source_file(text)
    print('已选择　' + str(source), flush=True)
    with binaries() as (encoder, probe):
        return export(source, encoder, probe)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (EOFError, KeyboardInterrupt):
        raise SystemExit('已取消，原片保留。')
    except (ValueError, RuntimeError, OSError, ArithmeticError, subprocess.SubprocessError,
            zipfile.BadZipFile) as exc:
        raise SystemExit(f'导出未完成，原片保留。{exc}')
