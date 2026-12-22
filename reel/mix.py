"""Final sound: cleaned-up voice, music that ducks under it, sound effects, -14 LUFS for Reels/TikTok."""
import subprocess

from .config import ASSETS

VOICE = "highpass=f=80,afftdn=nf=-28,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2"
# After DeepFilterNet has already removed the noise: same, without the ffmpeg denoiser.
VOICE_LIGHT = "highpass=f=80,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2"


def mix(video_in, out, duration, style, sfx, voice=VOICE):
    D = duration
    inputs = ["-i", str(video_in)]
    chains = [f"[0:a]{voice},asplit=2[voice][key]"]
    mixes = ["[voice]"]
    n = 1
    music = style.get("music")
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(ASSETS / "music" / music["file"])]
        chains.append(f"[{n}:a]atrim=0:{D:.3f},asetpts=N/SR/TB,lowpass=f=9000,volume={music['db']}dB,"
                      f"afade=t=in:d=0.8,afade=t=out:st={max(0, D - 2):.3f}:d=2,aformat=channel_layouts=stereo[mus];"
                      f"[mus][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[duck]")
        mixes.append("[duck]")
        n += 1
    else:
        chains[0] = f"[0:a]{voice}[voice]"
    for i, s in enumerate(sfx):
        inputs += ["-i", str(ASSETS / "sfx" / s["f"])]
        ms = int(round(s["t"] * 1000))
        chains.append(f"[{n}:a]volume={s['db']}dB,adelay={ms}|{ms},aformat=channel_layouts=stereo[s{i}]")
        mixes.append(f"[s{i}]")
        n += 1
    chains.append(f"{''.join(mixes)}amix=inputs={len(mixes)}:normalize=0:duration=first,"
                  f"loudnorm=I=-14:TP=-1:LRA=11,afade=t=out:st={max(0, D - 0.3):.3f}:d=0.3[out]")
    tmp = str(out) + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains),
                    "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-t", f"{D:.3f}", "-movflags", "+faststart", tmp], check=True)
    import os
    os.replace(tmp, out)


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    for line in reversed(r.stderr.splitlines()):
        line = line.strip()
        if line.startswith("I:"):
            return float(line.split()[1])
    return None
