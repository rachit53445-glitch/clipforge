import json, os, subprocess, tempfile, threading, time
from pathlib import Path
from urllib.parse import quote
import requests
from fastapi import FastAPI, BackgroundTasks, Header, HTTPException
from pydantic import BaseModel, HttpUrl
from groq import Groq

app = FastAPI(title="ClipForge AI Processing Worker")
ACTIVE = set()
LOCK = threading.Lock()

class Job(BaseModel):
    project_id: str
    user_id: str
    title: str = "My video"
    source_url: HttpUrl

def env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing worker environment variable: {name}")
    return value

def sb_headers():
    key = env("SUPABASE_SERVICE_ROLE_KEY")
    # Supabase sb_secret_* keys are API keys, not JWTs; sending them as
    # Authorization: Bearer causes PostgREST to reject requests with 401.
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    return headers

def update_project(project_id, status):
    url = env("SUPABASE_URL").rstrip("/") + f"/rest/v1/projects?id=eq.{quote(project_id)}"
    r = requests.patch(url, headers={**sb_headers(), "Content-Type":"application/json", "Prefer":"return=minimal"}, json={"status":status,"updated_at":time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, timeout=30)
    if not r.ok:
        raise RuntimeError(f"Supabase project update failed ({r.status_code}): {r.text[:500]}")

def upload_clip(user_id, project_id, clip_path, index, title, duration_seconds):
    bucket = "generated-clips"
    object_path = f"{user_id}/{project_id}/clip-{index:02d}.mp4"
    url = env("SUPABASE_URL").rstrip("/") + f"/storage/v1/object/{bucket}/{quote(object_path, safe='/')}"
    with open(clip_path, "rb") as f:
        r = requests.post(url, headers={**sb_headers(), "Content-Type":"video/mp4", "x-upsert":"true"}, data=f, timeout=180)
    r.raise_for_status()
    signed_url = env("SUPABASE_URL").rstrip("/") + f"/storage/v1/object/sign/{bucket}/{quote(object_path, safe='/')}"
    signed = requests.post(signed_url, headers={**sb_headers(), "Content-Type":"application/json"}, json={"expiresIn": 60*60*24*7}, timeout=30)
    signed.raise_for_status()
    signed_path = signed.json().get("signedURL", "")
    clip_url = signed_path if signed_path.startswith("http") else env("SUPABASE_URL").rstrip("/") + "/storage/v1" + signed_path
    row = {"project_id":project_id,"user_id":user_id,"title":title or f"Clip {index}","storage_path":object_path,"video_url":clip_url,"duration_seconds":int(duration_seconds)}
    ins = requests.post(env("SUPABASE_URL").rstrip("/") + "/rest/v1/generated_clips", headers={**sb_headers(),"Content-Type":"application/json","Prefer":"return=minimal"}, json=row, timeout=30)
    ins.raise_for_status()

def run_ffmpeg(args):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-1200:] or "FFmpeg failed")

def transcribe_audio(video, work):
    audio = work / "audio.mp3"
    run_ffmpeg(["-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(audio)])
    groq = Groq(api_key=env("GROQ_API_KEY"))
    chunks_dir = work / "audio_chunks"
    chunks_dir.mkdir()
    run_ffmpeg(["-i", str(audio), "-f", "segment", "-segment_time", "480", "-c", "copy", str(chunks_dir / "part-%03d.mp3")])
    transcript, segments, offset = [], [], 0.0
    for chunk in sorted(chunks_dir.glob("*.mp3")):
        with open(chunk, "rb") as f:
            result = groq.audio.transcriptions.create(file=(chunk.name, f.read()), model="whisper-large-v3-turbo", response_format="verbose_json", timestamp_granularities=["segment"])
        transcript.append(result.text or "")
        for seg in (getattr(result, "segments", None) or []):
            item = seg.model_dump() if hasattr(seg, "model_dump") else dict(seg)
            segments.append({"start":float(item.get("start",0))+offset,"end":float(item.get("end",0))+offset,"text":item.get("text","")})
        probe = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(chunk)],capture_output=True,text=True)
        offset += float(probe.stdout.strip() or 480)
    return " ".join(transcript), segments

def choose_moments(text, segments, duration):
    if not text.strip():
        raise RuntimeError("No speech was detected. This first version needs spoken audio to find highlight moments.")
    groq = Groq(api_key=env("GROQ_API_KEY"))
    prompt = "Choose up to 5 compelling, self-contained short-video highlights from this transcript. Prefer hooks, surprising claims, useful tips, strong opinions, stories, and punchlines. Each clip should be 20-60 seconds, avoid overlap, and stay inside the video duration. Return ONLY JSON: {\"clips\":[{\"start\":number,\"end\":number,\"title\":string}]}."
    stamped = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segments)[:24000]
    result = groq.chat.completions.create(model="llama-3.3-70b-versatile", temperature=0.2, response_format={"type":"json_object"}, messages=[{"role":"system","content":prompt},{"role":"user","content":f"Video duration: {duration:.1f} seconds\nTranscript:\n{stamped or text[:24000]}"}])
    data = json.loads(result.choices[0].message.content or "{}")
    clips = []
    for c in data.get("clips", []):
        start=max(0.0,float(c.get("start",0))); end=min(duration,float(c.get("end",0)))
        if 20 <= end-start <= 60:
            clips.append({"start":start,"end":end,"title":str(c.get("title", "Highlight"))[:80]})
    return clips[:5]

def process(job: Job):
    try:
        update_project(job.project_id, "processing")
        with tempfile.TemporaryDirectory(prefix="clipforge-") as tmp:
            work=Path(tmp); video=work/"source-video"
            with requests.get(str(job.source_url), stream=True, timeout=(20,300)) as r:
                r.raise_for_status()
                with open(video,"wb") as f:
                    for chunk in r.iter_content(1024*1024):
                        if chunk: f.write(chunk)
            probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(video)],capture_output=True,text=True)
            duration=float(probe.stdout.strip())
            if duration < 20: raise RuntimeError("Video must be at least 20 seconds long.")
            transcript, segments=transcribe_audio(video,work)
            moments=choose_moments(transcript,segments,duration)
            if not moments: raise RuntimeError("The AI could not find suitable 20-60 second highlights in this video.")
            for i,m in enumerate(moments,1):
                out=work/f"clip-{i:02d}.mp4"
                vf="scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"
                run_ffmpeg(["-ss",str(m["start"]),"-i",str(video),"-t",str(m["end"]-m["start"]),"-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","24","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)])
                upload_clip(job.user_id,job.project_id,out,i,m["title"],m["end"]-m["start"])
            update_project(job.project_id,"ready")
    except Exception as exc:
        try: update_project(job.project_id,"failed")
        except Exception: pass
        print(f"ClipForge processing failed for {job.project_id}: {exc}", flush=True)
    finally:
        with LOCK: ACTIVE.discard(job.project_id)

@app.get("/health")
def health(): return {"ok":True,"service":"clipforge-worker"}

@app.post("/process", status_code=202)
def enqueue(job: Job, background: BackgroundTasks, x_clipforge_secret: str = Header(default="")):
    if x_clipforge_secret != env("CLIPFORGE_WORKER_SECRET"):
        raise HTTPException(status_code=401, detail="Invalid worker secret")
    with LOCK:
        if job.project_id in ACTIVE: return {"ok":True,"status":"already_queued"}
        ACTIVE.add(job.project_id)
    background.add_task(process,job)
    return {"ok":True,"status":"queued"}
