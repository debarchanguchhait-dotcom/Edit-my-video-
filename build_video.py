import asyncio, os, random, subprocess, sys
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
if not KEY:
    raise SystemExit("Missing PIXABAY_API_KEY GitHub secret.")

TOPICS = [
    "planet earth from space", "earth rotation space", "ocean waves aerial",
    "storm clouds from space", "sunrise over horizon", "mountains nature landscape"
]

def search_and_download():
    files, credits = [], []
    for index, query in enumerate(TOPICS, 1):
        response = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": KEY, "q": query, "video_type": "film", "safesearch": "true", "per_page": 5},
            timeout=45,
        )
        response.raise_for_status()
        hits = response.json().get("hits", [])
        if not hits:
            continue
        hit = hits[0]
        choices = hit.get("videos", {})
        video = choices.get("medium") or choices.get("small") or choices.get("large")
        if not video or not video.get("url"):
            continue
        path = MEDIA / f"clip_{index}.mp4"
        with requests.get(video["url"], stream=True, timeout=90) as stream:
            stream.raise_for_status()
            with path.open("wb") as target:
                for chunk in stream.iter_content(1024 * 1024):
                    if chunk:
                        target.write(chunk)
        if path.stat().st_size > 100_000:
            files.append(path)
            credits.append(f"{hit.get('tags','video')} — {hit.get('user','Pixabay contributor')}: {hit.get('pageURL','')}")
    if not files:
        raise RuntimeError("Pixabay returned no downloadable clips. Try again later.")
    (OUT / "footage_credits.txt").write_text(
        "Footage sourced from Pixabay.\n" + "\n".join(credits) + "\n", encoding="utf-8"
    )
    return files

async def make_voice():
    voice = edge_tts.Communicate(SCRIPT, "en-US-AriaNeural", rate="-4%", volume="+0%")
    await voice.save(str(OUT / "narration.mp3"))

def render(files):
    audio = OUT / "narration.mp3"
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio)
    ], text=True).strip()
    total = float(probe)
    # Reuse the small set of retrieved shots in a paced sequence to cover the narration.
    segment = 18.0
    count = max(1, int(total // segment) + 1)
    chosen = [files[i % len(files)] for i in range(count)]
    cmd = ["ffmpeg", "-y"]
    for file in chosen:
        cmd += ["-stream_loop", "-1", "-i", str(file)]
    cmd += ["-i", str(audio)]
    filters = []
    labels = []
    for i in range(count):
        filters.append(
            f"[{i}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,"
            f"trim=duration={segment},setpts=PTS-STARTPTS[v{i}]"
        )
        labels.append(f"[v{i}]")
    filters.append("".join(labels) + f"concat=n={count}:v=1:a=0,trim=duration={total},setpts=PTS-STARTPTS[vout]")
    cmd += [
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", f"{count}:a",
        "-t", str(total), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
        str(OUT / "KNOWSPHERE_Earth_Stopped_Spinning.mp4")
    ]
    subprocess.run(cmd, check=True)

if __name__ == "__main__":
    files = search_and_download()
    asyncio.run(make_voice())
    render(files)
    print(f"Finished: {OUT / 'KNOWSPHERE_Earth_Stopped_Spinning.mp4'}")
