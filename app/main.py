"""
FastAPI server for the AI Video Editor - streaming parallel pipeline.

Endpoints
---------
POST   /upload            Upload a video file
POST   /prepare           Start parallel analysis + asset generation (replaces /analyze and /edit)
POST   /export            Export the prepared video via FFmpeg
POST   /edit              Legacy: full pipeline (prepare + export)
POST   /analyze           Legacy: alias for /prepare
GET    /jobs              List all jobs
GET    /status/{job_id}   Get current job status
GET    /download/{job_id} Download the finished video
GET    /preview/{job_id}  Get a preview thumbnail
WS     /ws/{job_id}       Real-time events via WebSocket
"""

import asyncio
import json
import logging
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import (
    FastAPI,
    File,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from api.orchestrator import prepare_video, export_video, analyze_video_pipeline, generate_assets
from api.ffmpeg_engine import get_video_info
from api import config

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
FRONTEND_DIR = BASE_DIR / "frontend"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Tu editor de video con IA",
    version="3.0.0",
    description="Automated short-form video editing powered by AI -- streaming parallel pipeline.",
)

# CORS -- allow local frontend dev servers
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
if FRONTEND_DIR.is_dir():
    app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse("/frontend/index.html")


# ---------------------------------------------------------------------------
# In-memory stores
# ---------------------------------------------------------------------------
jobs: Dict[str, Dict[str, Any]] = {}
ws_connections: Dict[str, list] = {}
prepared_cache: Dict[str, dict] = {}  # Stores prepared data by job_id


# ---------------------------------------------------------------------------
# WebSocket broadcasting
# ---------------------------------------------------------------------------

def _broadcast(job_id: str, event: str, data: dict):
    """Send event to all WebSocket connections for a job."""
    msg = {"event": event, "data": data}

    # Update job metadata
    jobs[job_id]["last_event"] = event
    jobs[job_id]["last_data"] = data
    if event == "progress":
        jobs[job_id]["progress"] = data.get("percent", 0)
        jobs[job_id]["message"] = data.get("message", "")

    conns = ws_connections.get(job_id, [])
    for ws in conns:
        try:
            asyncio.get_event_loop().create_task(ws.send_json(msg))
        except Exception:
            pass


def _make_stream_cb(job_id: str):
    """Create a stream callback that broadcasts events via WebSocket."""
    def cb(event: str, data: dict):
        _broadcast(job_id, event, data)
    return cb


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class PrepareRequest(BaseModel):
    file_id: str
    options: Optional[Dict[str, Any]] = None


class ExportRequest(BaseModel):
    job_id: str  # The prepare job_id
    options: Optional[Dict[str, Any]] = None


class EditRequest(BaseModel):
    file_id: str
    instructions: str = ""
    options: Optional[Dict[str, Any]] = None


class AnalyzeRequest(BaseModel):
    file_id: str


class InterpretRequest(BaseModel):
    job_id: str
    prompt: str


class GenerateAssetsRequest(BaseModel):
    job_id: str
    edit_plan: Dict[str, Any]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_upload(file_id: str) -> str:
    """Locate an uploaded file by file_id. Raises HTTPException if not found."""
    matches = list(UPLOAD_DIR.glob(f"{file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="file_id not found")
    return str(matches[0])


def _create_job(job_type: str) -> str:
    """Create a new job entry and return the job_id."""
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {
        "state": "pending",
        "progress": 0,
        "message": "Queued",
        "job_type": job_type,
        "output_path": None,
        "error": None,
        "last_event": None,
        "last_data": None,
    }
    return job_id


# ---------------------------------------------------------------------------
# Background task runners
# ---------------------------------------------------------------------------

async def _run_prepare(job_id: str, video_path: str, options: dict):
    """Run the parallel analysis + asset generation pipeline (legacy)."""
    jobs[job_id]["state"] = "processing"
    stream_cb = _make_stream_cb(job_id)
    try:
        prepared = await prepare_video(video_path, stream_cb=stream_cb, options=options)
        prepared_cache[job_id] = prepared
        jobs[job_id]["state"] = "ready"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"] = "Listo para exportar"
    except Exception as exc:
        logger.exception("Prepare job %s failed", job_id)
        jobs[job_id]["state"] = "error"
        jobs[job_id]["error"] = str(exc)
        _broadcast(job_id, "error", {"message": str(exc)})


async def _run_analyze(job_id: str, video_path: str):
    """Run analysis-only pipeline (no B-roll/SFX)."""
    jobs[job_id]["state"] = "processing"
    stream_cb = _make_stream_cb(job_id)
    try:
        prepared = await analyze_video_pipeline(video_path, stream_cb=stream_cb)
        prepared_cache[job_id] = prepared
        jobs[job_id]["state"] = "analyzed"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"] = "Analisis completo. Configura tu edicion."
    except Exception as exc:
        logger.exception("Analyze job %s failed", job_id)
        jobs[job_id]["state"] = "error"
        jobs[job_id]["error"] = str(exc)
        _broadcast(job_id, "error", {"message": str(exc)})


async def _run_generate_assets(job_id: str, analyze_job_id: str, edit_plan: dict):
    """Generate B-roll + SFX based on edit plan."""
    jobs[job_id]["state"] = "processing"
    stream_cb = _make_stream_cb(job_id)
    try:
        prepared = prepared_cache.get(analyze_job_id)
        if not prepared:
            raise ValueError(f"No analysis data for job {analyze_job_id}")
        updated = await generate_assets(prepared, edit_plan, stream_cb=stream_cb)
        prepared_cache[analyze_job_id] = updated
        jobs[job_id]["state"] = "ready"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"] = "Assets generados. Listo para exportar."
    except Exception as exc:
        logger.exception("Generate assets job %s failed", job_id)
        jobs[job_id]["state"] = "error"
        jobs[job_id]["error"] = str(exc)
        _broadcast(job_id, "error", {"message": str(exc)})


async def _run_export(job_id: str, prepare_job_id: str, options: dict):
    """Run FFmpeg export using prepared data."""
    jobs[job_id]["state"] = "processing"
    stream_cb = _make_stream_cb(job_id)
    try:
        prepared = prepared_cache.get(prepare_job_id)
        if not prepared:
            raise ValueError(f"No prepared data for job {prepare_job_id}")

        output = await export_video(prepared, options=options, stream_cb=stream_cb)

        final_dir = OUTPUT_DIR / job_id
        final_dir.mkdir(parents=True, exist_ok=True)
        final_path = final_dir / Path(output).name
        shutil.copy2(output, final_path)

        jobs[job_id]["state"] = "done"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"] = "Export complete"
        jobs[job_id]["output_path"] = str(final_path)
        _broadcast(job_id, "export_complete", {"path": str(final_path)})
    except Exception as exc:
        logger.exception("Export job %s failed", job_id)
        jobs[job_id]["state"] = "error"
        jobs[job_id]["error"] = str(exc)
        _broadcast(job_id, "error", {"message": str(exc)})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    """Upload a video file. Returns a file_id and video_info."""
    file_id = uuid.uuid4().hex[:12]
    ext = Path(file.filename or "video.mp4").suffix or ".mp4"
    dest = UPLOAD_DIR / f"{file_id}{ext}"

    with open(dest, "wb") as fh:
        while chunk := await file.read(1024 * 1024):
            fh.write(chunk)

    # Probe video info
    try:
        info = get_video_info(str(dest))
    except Exception:
        info = {}

    logger.info("Uploaded %s -> %s", file.filename, dest)
    return JSONResponse(
        {
            "file_id": file_id,
            "filename": file.filename,
            "path": str(dest),
            "video_info": info,
        },
        status_code=201,
    )


@app.post("/prepare")
async def start_prepare(req: PrepareRequest):
    """Start parallel analysis + asset generation. Connect via WS for real-time events."""
    video_path = _find_upload(req.file_id)
    job_id = _create_job("prepare")
    asyncio.create_task(_run_prepare(job_id, video_path, req.options or {}))
    return {"job_id": job_id}


@app.post("/analyze-video")
async def start_analyze_video(req: AnalyzeRequest):
    """Start analysis-only pipeline (no B-roll/SFX). Configure via /interpret after."""
    video_path = _find_upload(req.file_id)
    job_id = _create_job("analyze")
    asyncio.create_task(_run_analyze(job_id, video_path))
    return {"job_id": job_id}


@app.post("/interpret")
async def interpret_prompt(req: InterpretRequest):
    """Interpret user editing instructions via Gemini and return a structured edit plan."""
    prepared = prepared_cache.get(req.job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No analysis data. Run /analyze-video first.")
    try:
        from api.prompt_interpreter import interpret_editing_prompt
        edit_plan = await asyncio.to_thread(
            interpret_editing_prompt,
            prepared,
            req.prompt,
        )
        return {"edit_plan": edit_plan, "job_id": req.job_id}
    except Exception as exc:
        logger.exception("Interpret failed for job %s", req.job_id)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/generate-assets")
async def start_generate_assets(req: GenerateAssetsRequest):
    """Generate B-roll + SFX based on the edit plan. Requires completed /analyze-video."""
    if req.job_id not in prepared_cache:
        raise HTTPException(status_code=400, detail="No analysis data. Run /analyze-video first.")
    asset_job_id = _create_job("generate_assets")
    asyncio.create_task(_run_generate_assets(asset_job_id, req.job_id, req.edit_plan))
    return {"job_id": asset_job_id, "analyze_job_id": req.job_id}


@app.post("/export")
async def start_export(req: ExportRequest):
    """Export the prepared video. Must have a completed prepare or analyze job."""
    if req.job_id not in prepared_cache:
        raise HTTPException(status_code=400, detail="No prepared data. Run /prepare or /analyze-video first.")
    export_job_id = _create_job("export")
    asyncio.create_task(_run_export(export_job_id, req.job_id, req.options or {}))
    return {"job_id": export_job_id, "prepare_job_id": req.job_id}


# Legacy /edit endpoint -- runs prepare + export as a single pipeline
@app.post("/edit")
async def start_edit(req: EditRequest):
    """Legacy: full pipeline (prepare + export in sequence)."""
    video_path = _find_upload(req.file_id)
    job_id = _create_job("edit")

    async def _run():
        jobs[job_id]["state"] = "processing"
        stream_cb = _make_stream_cb(job_id)
        try:
            prepared = await prepare_video(video_path, stream_cb=stream_cb)
            prepared_cache[job_id] = prepared
            output = await export_video(prepared, options=req.options, stream_cb=stream_cb)

            final_dir = OUTPUT_DIR / job_id
            final_dir.mkdir(parents=True, exist_ok=True)
            final_path = final_dir / Path(output).name
            shutil.copy2(output, final_path)

            jobs[job_id]["state"] = "done"
            jobs[job_id]["progress"] = 100
            jobs[job_id]["message"] = "Editing complete"
            jobs[job_id]["output_path"] = str(final_path)
            _broadcast(job_id, "export_complete", {"path": str(final_path)})
        except Exception as exc:
            logger.exception("Edit job %s failed", job_id)
            jobs[job_id]["state"] = "error"
            jobs[job_id]["error"] = str(exc)
            _broadcast(job_id, "error", {"message": str(exc)})

    asyncio.create_task(_run())
    return {"job_id": job_id}


# Legacy /analyze endpoint -- alias for /prepare
@app.post("/analyze")
async def start_analyze(req: PrepareRequest):
    """Legacy: alias for /prepare."""
    return await start_prepare(req)


@app.get("/jobs")
async def list_jobs():
    """List all jobs and their status."""
    return {
        jid: {k: v for k, v in j.items() if k not in ("last_data",)}
        for jid, j in jobs.items()
    }


@app.get("/status/{job_id}")
async def get_status(job_id: str):
    """Get current status of a job."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="job_id not found")
    job = jobs[job_id]
    return {
        "job_id": job_id,
        "state": job["state"],
        "progress": job["progress"],
        "message": job.get("message", ""),
        "job_type": job.get("job_type"),
        "output_path": job.get("output_path"),
        "error": job.get("error"),
        "last_event": job.get("last_event"),
    }


@app.get("/download/{job_id}")
async def download_video(job_id: str):
    """Download the finished video for a completed job."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="job_id not found")
    job = jobs[job_id]
    if job["state"] != "done":
        raise HTTPException(
            status_code=409,
            detail=f"Job state is '{job['state']}', not 'done'",
        )
    output_path = job.get("output_path")
    if not output_path or not Path(output_path).is_file():
        raise HTTPException(status_code=500, detail="Output file missing")
    return FileResponse(
        output_path,
        media_type="video/mp4",
        filename=Path(output_path).name,
    )


@app.get("/preview/{job_id}")
async def preview_thumbnail(job_id: str):
    """Return a JPEG thumbnail for the job's output video."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="job_id not found")
    job = jobs[job_id]
    video_path = job.get("output_path")
    if not video_path or not Path(video_path).is_file():
        raise HTTPException(
            status_code=409,
            detail="No video available for preview yet",
        )
    thumb_path = Path(video_path).with_suffix(".jpg")
    if not thumb_path.is_file():
        try:
            subprocess.run(
                [
                    config.FFMPEG,
                    "-y", "-i", video_path,
                    "-ss", "1",
                    "-frames:v", "1",
                    str(thumb_path),
                ],
                capture_output=True,
                check=True,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Thumbnail generation failed: {exc}",
            )
    return FileResponse(str(thumb_path), media_type="image/jpeg")


# ---------------------------------------------------------------------------
# Subtitle Editing Endpoints
# ---------------------------------------------------------------------------

class SubtitleUpdateRequest(BaseModel):
    job_id: str
    index: int
    text: Optional[str] = None
    start: Optional[float] = None
    end: Optional[float] = None

class SubtitleAddRequest(BaseModel):
    job_id: str
    text: str
    start: float
    end: float
    index: int = -1

@app.get("/qa-corte/{job_id}")
async def get_qa_corte(job_id: str):
    """Corte fino de un trabajo preparado: muletillas, tropiezos, pausas y diferencias con el guion."""
    from api.corte_fino import informe_markdown
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data for this job")
    informe = prepared.get("qa_corte") or {}
    keep = prepared.get("keep_segments") or []
    return {
        "modo": prepared.get("modo"),
        "duracion_original": round(prepared.get("duration", 0), 2),
        "duracion_cortada": round(sum(e - s for s, e in keep), 2) if keep else round(prepared.get("duration", 0), 2),
        "silencios": len(prepared.get("silences") or []),
        "cortes": len(prepared.get("fillers") or []),
        "broll": len(prepared.get("broll_clips") or []),
        "informe": informe,
        "markdown": informe_markdown(informe) if informe else "",
    }


@app.get("/plantillas")
async def get_plantillas():
    """Catálogo de plantillas de subtítulos y si el motor ASS las dibuja."""
    from api.plantillas_ass import cargar_catalogo
    return {k: {"nombre": v.get("nombre"), "descripcion": v.get("descripcion"), "ass": v.get("ass", {})}
            for k, v in cargar_catalogo().items()}


@app.get("/subtitles/{job_id}")
async def get_subtitles(job_id: str):
    """Get editable subtitles for a prepared job."""
    from api.subtitle_editor import load_subtitles
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data for this job")
    ass_path = prepared.get("subtitles_ass")
    if not ass_path:
        raise HTTPException(status_code=404, detail="No subtitles available")
    subs = load_subtitles(ass_path)
    return {"subtitles": subs, "language": prepared.get("language", "unknown"), "ass_path": ass_path}

@app.put("/subtitles/{job_id}")
async def update_subtitle(job_id: str, req: SubtitleUpdateRequest):
    """Update a single subtitle entry."""
    from api.subtitle_editor import update_subtitle as _update_sub
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    ass_path = prepared.get("subtitles_ass")
    if not ass_path:
        raise HTTPException(status_code=404, detail="No subtitles")
    _update_sub(ass_path, req.index, text=req.text, start=req.start, end=req.end)
    return {"ok": True}

@app.post("/subtitles/{job_id}/add")
async def add_subtitle(job_id: str, req: SubtitleAddRequest):
    """Add a new subtitle entry."""
    from api.subtitle_editor import add_subtitle as _add_sub
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    ass_path = prepared.get("subtitles_ass")
    if not ass_path:
        raise HTTPException(status_code=404, detail="No subtitles")
    _add_sub(ass_path, req.text, req.start, req.end, req.index)
    return {"ok": True}

@app.delete("/subtitles/{job_id}/{index}")
async def delete_subtitle(job_id: str, index: int):
    """Delete a subtitle entry."""
    from api.subtitle_editor import remove_subtitle as _rm_sub
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    ass_path = prepared.get("subtitles_ass")
    if not ass_path:
        raise HTTPException(status_code=404, detail="No subtitles")
    _rm_sub(ass_path, index)
    return {"ok": True}

@app.post("/correct-subtitles/{job_id}")
async def correct_subtitles(job_id: str):
    """Auto-correct spelling/grammar in all subtitles."""
    from api.subtitle_editor import load_subtitles, correct_text, save_subtitles, detect_language
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    ass_path = prepared.get("subtitles_ass")
    if not ass_path:
        raise HTTPException(status_code=404, detail="No subtitles")
    subs = load_subtitles(ass_path)
    all_text = " ".join(s["text"] for s in subs)
    lang = detect_language(all_text)
    corrected = 0
    for s in subs:
        original = s["text"]
        fixed = correct_text(original, lang)
        if fixed != original:
            s["text"] = fixed
            corrected += 1
    width = prepared.get("video_info", {}).get("width", 1080)
    height = prepared.get("video_info", {}).get("height", 1920)
    save_subtitles(subs, ass_path, width=width, height=height)
    return {"corrected": corrected, "total": len(subs), "language": lang}

# ---------------------------------------------------------------------------
# B-roll Preview Endpoint
# ---------------------------------------------------------------------------

@app.get("/broll/{job_id}")
async def get_broll_clips(job_id: str):
    """Get B-roll clips info for preview."""
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    clips = prepared.get("broll_clips", [])
    return {"clips": clips, "count": len(clips)}

@app.get("/broll-file/{job_id}/{index}")
async def serve_broll_file(job_id: str, index: int):
    """Serve a B-roll video file for preview."""
    prepared = prepared_cache.get(job_id)
    if not prepared:
        raise HTTPException(status_code=404, detail="No prepared data")
    clips = prepared.get("broll_clips", [])
    if index < 0 or index >= len(clips):
        raise HTTPException(status_code=404, detail="B-roll index out of range")
    clip_path = clips[index].get("path", "")
    if not clip_path or not Path(clip_path).is_file():
        raise HTTPException(status_code=404, detail="B-roll file not found")
    return FileResponse(clip_path, media_type="video/mp4")


@app.websocket("/ws/{job_id}")
async def ws_progress(ws: WebSocket, job_id: str):
    """
    WebSocket endpoint for real-time events.

    Messages sent to client:
    {
        "event": "scenes_detected",
        "data": { ... event-specific data ... }
    }
    """
    await ws.accept()

    if job_id not in jobs:
        await ws.send_json({"event": "error", "data": {"message": "job_id not found"}})
        await ws.close()
        return

    # Register connection
    ws_connections.setdefault(job_id, []).append(ws)

    try:
        # Send current state immediately
        job = jobs[job_id]
        await ws.send_json({"event": "status", "data": {
            "state": job["state"],
            "progress": job["progress"],
            "message": job.get("message", ""),
            "last_event": job.get("last_event"),
        }})

        # Keep alive until client disconnects or job finishes
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=30)
                # Handle any client commands if needed
                try:
                    client_msg = json.loads(msg)
                    # Could handle "cancel" or other commands here
                except json.JSONDecodeError:
                    pass
            except asyncio.TimeoutError:
                # Send heartbeat
                job = jobs.get(job_id, {})
                await ws.send_json({"event": "heartbeat", "data": {
                    "state": job.get("state", "unknown"),
                    "progress": job.get("progress", 0),
                }})
                if job.get("state") in ("done", "error", "ready"):
                    break

    except WebSocketDisconnect:
        pass
    finally:
        conns = ws_connections.get(job_id, [])
        if ws in conns:
            conns.remove(ws)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def _startup():
    logger.info(
        "Tu editor de video con IA v3.0 running. Upload dir: %s, Output dir: %s",
        UPLOAD_DIR,
        OUTPUT_DIR,
    )


# ---------------------------------------------------------------------------
# Dev entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
