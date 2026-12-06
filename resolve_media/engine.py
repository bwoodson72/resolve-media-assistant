"""Media inspection and conversion planning, independent of Qt."""
from dataclasses import dataclass
from pathlib import Path
import json
import subprocess
import shutil
import math

@dataclass(frozen=True)
class Media:
    path: Path
    duration: float
    video: dict | None
    audio: tuple
    alpha: bool
    container: str

def dependencies():
    return [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]

def inspect(path):
    path = Path(path).resolve()
    result = subprocess.run(["ffprobe", "-v", "error", "-show_streams",
                             "-show_format", "-of", "json", str(path)],
                            capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Cannot read media")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = tuple(s for s in streams if s.get("codec_type") == "audio")
    fmt = data.get("format", {})
    try:
        duration = float(fmt.get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    if not math.isfinite(duration) or duration < 0:
        duration = 0
    if not video and not audio:
        raise ValueError("No usable video or audio streams")
    pix = (video or {}).get("pix_fmt", "")
    alpha = pix.startswith(("yuva", "gbrap", "rgba", "bgra", "argb", "abgr", "ya", "ayuv", "vuya")) or pix == "pal8" or str((video or {}).get("tags", {}).get("alpha_mode", "")) == "1"
    return Media(path, duration, video, audio, alpha, fmt.get("format_name", ""))

@dataclass(frozen=True)
class Plan:
    media: Media
    output: Path
    label: str
    options: tuple
    estimated_bytes: int | None

def plan(media, folder, purpose="auto", quality="high"):
    if purpose not in ("auto", "editing", "proxy", "alpha", "audio"):
        raise ValueError("Unknown conversion purpose")
    if quality not in ("small", "high", "maximum"):
        raise ValueError("Unknown quality")
    folder = Path(folder).resolve()
    if purpose == "audio" or not media.video:
        if not media.audio:
            raise ValueError("This file has no audio")
        suffix, label = ".wav", "Uncompressed audio"
        options = ("-map", "0:a:0", "-vn", "-c:a", "pcm_s24le")
        a = media.audio[0]
        rate = int(a.get("sample_rate") or 48000) * int(a.get("channels") or 2) * 3
    else:
        if media.duration <= 0:
            raise ValueError("Still image or unknown duration; not converted automatically")
        v = media.video
        width, height = int(v["width"]), int(v["height"])
        try:
            n, d = map(int, v.get("avg_frame_rate", "30/1").split("/"))
            fps = n / d if d and n else 30
        except (ValueError, ZeroDivisionError):
            fps = 30
        suffix = ".mov"
        maps = ("-map", "0:" + str(v["index"]), "-map", "0:a?")
        if media.alpha or purpose == "alpha":
            label = "Transparency-preserving video"
            options = maps + ("-c:v", "prores_ks", "-profile:v", "4",
                              "-pix_fmt", "yuva444p10le", "-alpha_bits", "16")
            factor = 1.5
        else:
            profile = "dnxhr_lb" if purpose == "proxy" else {
                "small": "dnxhr_sq", "high": "dnxhr_hq", "maximum": "dnxhr_hqx"}[quality]
            label = "Lightweight editing copy" if purpose == "proxy" else "Editing-friendly video"
            pix = "yuv422p10le" if profile == "dnxhr_hqx" else "yuv422p"
            options = maps + ("-c:v", "dnxhd", "-profile:v", profile, "-pix_fmt", pix)
            factor = {"dnxhr_lb": .16, "dnxhr_sq": .5, "dnxhr_hq": .8, "dnxhr_hqx": 1.0}[profile]
        options += ("-c:a", "pcm_s24le")
        rate = width * height * fps * factor / 2 + 576000 * len(media.audio)
    output = folder / (media.path.stem + "_resolve" + suffix)
    estimate = int(rate * media.duration * 1.1) if media.duration else None
    return Plan(media, output, label, options, estimate)

def command(plan, temporary):
    """Use an explicitly chosen temporary path; never overwrite an input."""
    temporary = Path(temporary).resolve()
    if temporary == plan.media.path or temporary == plan.output.resolve():
        raise ValueError("Unsafe temporary path")
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-n"]
    # FFmpeg's native VP8/VP9 decoder may discard WebM alpha.
    video = plan.media.video or {}
    if plan.media.alpha and video.get("codec_name") in ("vp8", "vp9"):
        args += ["-c:v", "libvpx-vp9" if video["codec_name"] == "vp9" else "libvpx"]
    return args + ["-i", str(plan.media.path), *plan.options, "-progress", "pipe:1",
                   "-nostats", str(temporary)]

def progress_fraction(line, duration):
    if not duration or not line.startswith("out_time_us="):
        return None
    try:
        return min(.99, max(0., int(line.split("=", 1)[1]) / 1e6 / duration))
    except ValueError:
        return None

def explain_error(message):
    text = message.lower()
    for needle, explanation in (
        ("no space left", "The output drive has run out of space."),
        ("permission denied", "The file or folder cannot be accessed."),
        ("invalid data", "The source may be incomplete, damaged or unsupported."),
        ("unknown encoder", "This FFmpeg installation lacks the required encoder."),
        ("file exists", "An output with this name already exists."),
    ):
        if needle in text:
            return explanation
    return "Conversion failed. See technical details for the cause."
