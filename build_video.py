import asyncio, os, re, subprocess, textwrap
from pathlib import Path
import requests
import edge_tts

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
MEDIA = OUT / "media"
OUT.mkdir(exist_ok=True)
MEDIA.mkdir(exist_ok=True)
SCRIPT = (ROOT / "script.txt").read_text(encoding="utf-8").strip()
KEY = os.environ.get("PIXABAY_API_KEY")

SCENES = [
    "planet earth from space", "earth rotating globe stars", "earth horizon sunrise space",
    "aerial ocean waves cinematic", "ocean currents aerial", "dramatic storm clouds",
    "lightning storm clouds landscape", "sunrise over mountains", "night sky stars timelapse",
    "polar ice aerial landscape", "forest canopy aerial", "desert landscape aerial",
    "ocean underwater sunlight", "planet earth atmosphere space", "moon orbit earth space",
    "mountain clouds cinematic", "waves coastline aerial", "earth from space blue planet"
]

def run(cmd):
    subprocess.run(cmd, check=True)

def search_and_download():
    if not KEY:
        raise SystemExit("Missing PIXABAY_API_KEY GitHub secret.")
    files, credits, seen = [], [], set()
    for index, query in enumerate(SCENES, 1):
        response = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": KEY, "q": query, "video_type": "film", "safesearch": "true", "per_page": 10},
            timeout=45,
        )
        response.raise_for_status()
        hits = response.json().get("hits", [])
        hit = next((h for h in hits if h.get("id") not in seen), None)
        if not hit:
            continue
        seen.add(hit.get("id"))
        variants = hit.get("videos", {})
        video = variants.get("large") or variants.get("medium") or variants.get("small")
        if not video or not video.get("url"):
            continue
        path = MEDIA / f"clip_{index:02d}.mp4"
        with requests.get(video["url"], stream=True, timeout=120) as stream:
            stream.raise_for_status()
            with path.open("wb") as target:
                for chunk in stream.iter_content(1024 * 1024):
                    if chunk:
                        target.write(chunk)
        if path.stat().st_size > 100_000:
            files.append(path)
            credits.append(f"{hit.get('tags','video')} — {hit.get('user','Pixabay contributor')}: {hit.get('pageURL','')}")
    if len(files) < 4:
        raise RuntimeError(f"Only {len(files)} usable stock clips found. Need at least 4; try again later.")
    (OUT / "footage_credits.txt").write_text(
        "Footage sourced from Pixabay. Review each item against the current Pixabay Content License before publishing.\n"
        + "\n".join(credits) + "\n", encoding="utf-8"
    )
    return files

async def make_voice():
    voice = edge_tts.Communicate(SCRIPT, "en-US-AriaNeural", rate="-4%", volume="+0%")
    await voice.save(str(OUT / "narration.mp3"))

def duration(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip())

def make_subtitles(audio_duration):
    # Sentence-timed captions, proportionally paced to the generated narration.
    clean = re.sub(r"(?m)^CHAPTER\s+\d+\s+—.*$", "", SCRIPT)
    clean = re.sub(r"(?m)^KNOWSPHERE.*$", "", clean)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    weights = [max(1, len(s.split())) for s in sentences]
    total = sum(weights)
    def stamp(seconds):
        ms = int(seconds * 1000)
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        sec, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{sec:02},{ms:03}"
    cursor, lines = 0.0, []
    for i, (sentence, weight) in enumerate(zip(sentences, weights), 1):
        span = audio_duration * weight / total
        start, end = cursor, min(audio_duration, cursor + span)
        # Split long sentences into readable two-line caption cards.
        wrapped = textwrap.fill(sentence, width=66)
        lines += [str(i), f"{stamp(start)} --> {stamp(end)}", wrapped, ""]
        cursor = end
    (OUT / "captions.srt").write_text("\n".join(lines), encoding="utf-8")

def make_ambient_music(total):
    # Original synthesized ambient bed; no commercial music track is copied.
    out = OUT / "original_ambient_music.wav"
    graph = (
        "[0:a]lowpass=f=260,volume=0.10[a0];"
        "[1:a]lowpass=f=520,volume=0.045[a1];"
        "[2:a]lowpass=f=900,volume=0.025[a2];"
        "[a0][a1][a2]amix=inputs=3:normalize=0,"
        f"afade=t=in:st=0:d=5,afade=t=out:st={max(0,total-8):.2f}:d=8,volume=0.8[out]"
    )
    run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={total}",
        "-f", "lavfi", "-i", f"sine=frequency=164.81:sample_rate=48000:duration={total}",
        "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={total}",
        "-filter_complex", graph, "-map", "[out]", "-c:a", "pcm_s16le", str(out)
    ])
    return out

def render(files):
    narration = OUT / "narration.mp3"
    total = duration(narration)
    make_subtitles(total)
    music = make_ambient_music(total)
    segment = 14.0
    count = max(1, int(total // segment) + 1)
    chosen = [files[i % len(files)] for i in range(count)]
    cmd = ["ffmpeg", "-y"]
    for file in chosen:
        cmd += ["-stream_loop", "-1", "-i", str(file)]
    narration_idx = count
    music_idx = count + 1
    cmd += ["-i", str(narration), "-i", str(music)]
    filters, labels = [], []
    for i in range(count):
        length = min(segment, total - i * segment)
        fade = min(0.7, length / 4)
        filters.append(
            f"[{i}:v]scale=1920:1080:force_original_aspect_ratio=increase,"
            f"crop=1920:1080,setsar=1,fps=30,eq=contrast=1.04:saturation=1.08:brightness=-0.01,"
            f"trim=duration={length:.3f},setpts=PTS-STARTPTS,"
            f"fade=t=in:st=0:d={fade:.2f},"
            f"fade=t=out:st={max(0,length-fade):.2f}:d={fade:.2f}[v{i}]"
        )
        labels.append(f"[v{i}]")
    filters.append("".join(labels) + f"concat=n={count}:v=1:a=0,trim=duration={total:.3f},setpts=PTS-STARTPTS,"
                   f"subtitles='{OUT / 'captions.srt'}':force_style='FontName=DejaVu Sans,FontSize=22,Outline=2,Shadow=1,Alignment=2,MarginV=42',"
                   "drawtext=text='KNOWSPHERE':fontcolor=white@0.82:fontsize=28:x=54:y=48:shadowcolor=black@0.7:shadowx=2:shadowy=2[vout]")
    filters.append(
        f"[{narration_idx}:a]volume=1.0,highpass=f=80,lowpass=f=14000[narr];"
        f"[{music_idx}:a]volume=0.16[bed];"
        "[narr][bed]amix=inputs=2:duration=first:dropout_transition=3,"
        "loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=1.5[outa]"
    )
    cmd += [
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[outa]",
        "-t", str(total), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(OUT / "KNOWSPHERE_Earth_Stopped_Spinning.mp4")
    ]
    run(cmd)

if __name__ == "__main__":
    footage = search_and_download()
    asyncio.run(make_voice())
    render(footage)
    print(f"Finished: {OUT / 'KNOWSPHERE_Earth_Stopped_Spinning.mp4'}")
