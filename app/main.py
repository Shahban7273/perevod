from __future__ import annotations

import os
import uuid
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .storage import JobStorage, JobStatus
from .utils import ensure_directories, replace_audio_with_file, replace_audio_with_silence


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(ROOT_DIR, "data")
UPLOADS_DIR = os.path.abspath(os.path.join(DATA_DIR, "uploads"))
OUTPUTS_DIR = os.path.abspath(os.path.join(DATA_DIR, "outputs"))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

ensure_directories([UPLOADS_DIR, OUTPUTS_DIR, STATIC_DIR])

app = FastAPI(title="Audio Replace MVP")

if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=TEMPLATES_DIR)

storage = JobStorage()


@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/replace-audio")
async def replace_audio(
    background_tasks: BackgroundTasks,
    request: Request,
    video_file: UploadFile = File(...),
    audio_file: Optional[UploadFile] = File(None),
    target_language: Optional[str] = Form(None),
):
    if video_file.content_type and not video_file.content_type.startswith("video/"):
        raise HTTPException(status_code=400, detail="Uploaded video must be a video file")

    job_id = str(uuid.uuid4())

    video_ext = os.path.splitext(video_file.filename or "video")[1] or ".mp4"
    video_path = os.path.join(UPLOADS_DIR, f"{job_id}_video{video_ext}")
    with open(video_path, "wb") as vf:
        vf.write(await video_file.read())

    audio_path = None
    if audio_file is not None and audio_file.filename:
        audio_ext = os.path.splitext(audio_file.filename)[1] or ".m4a"
        audio_path = os.path.join(UPLOADS_DIR, f"{job_id}_audio{audio_ext}")
        with open(audio_path, "wb") as af:
            af.write(await audio_file.read())

    output_path = os.path.join(OUTPUTS_DIR, f"{job_id}.mp4")

    storage.create_job(
        job_id=job_id,
        video_path=video_path,
        audio_path=audio_path,
        output_path=output_path,
        target_language=target_language,
    )

    def run_job() -> None:
        storage.update_status(job_id, JobStatus.processing)
        try:
            if audio_path:
                replace_audio_with_file(video_path=video_path, audio_path=audio_path, output_path=output_path)
            else:
                replace_audio_with_silence(video_path=video_path, output_path=output_path)
            storage.update_status(job_id, JobStatus.completed)
        except Exception as exc:  # noqa: BLE001
            storage.fail_job(job_id, str(exc))

    background_tasks.add_task(run_job)

    return JSONResponse({"job_id": job_id, "status": "queued"})


@app.get("/api/job/{job_id}")
async def get_job(job_id: str):
    job = storage.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    response = {
        "job_id": job.job_id,
        "status": job.status.value,
        "error": job.error_message,
    }
    if job.status == JobStatus.completed:
        response["download_url"] = f"/download/{job.job_id}"
    return JSONResponse(response)


@app.get("/download/{job_id}")
async def download(job_id: str):
    job = storage.get_job(job_id)
    if not job or job.status != JobStatus.completed or not os.path.isfile(job.output_path):
        raise HTTPException(status_code=404, detail="File not ready")
    filename = os.path.basename(job.output_path)
    return FileResponse(job.output_path, media_type="video/mp4", filename=filename)
