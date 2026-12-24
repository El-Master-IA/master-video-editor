"""
Replicate AI Service -- access open-source models via the Replicate API.

Uses the ``replicate`` Python package to run models for transcription,
video background removal, face detection, and audio enhancement.
"""

import asyncio
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import replicate

from . import config

logger = logging.getLogger(__name__)


def _configure() -> None:
    """Set the REPLICATE_API_TOKEN environment variable from config."""
    token = config.get_api_key("REPLICATE_API_TOKEN")
    os.environ["REPLICATE_API_TOKEN"] = token


def _ensure_output_path(output_path: Optional[str], suffix: str) -> str:
    """Return *output_path* or generate a temp path with the given suffix."""
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        return output_path
    tmp_dir = config.get("temp_dir", tempfile.gettempdir())
    os.makedirs(tmp_dir, exist_ok=True)
    return os.path.join(tmp_dir, f"{uuid.uuid4().hex}{suffix}")


async def _download_file(url: str, output_path: str) -> str:
    """Download a file from *url* and save it to *output_path*."""
    logger.info("Downloading %s -> %s", url, output_path)
    async with httpx.AsyncClient(timeout=300) as client:
        response = await client.get(url)
        response.raise_for_status()
        with open(output_path, "wb") as fh:
            fh.write(response.content)
    logger.info("Download complete: %s (%d bytes)", output_path, os.path.getsize(output_path))
    return output_path


def _run_model(model: str, input_data: dict) -> Any:
    """Run a Replicate model synchronously and return the output."""
    _configure()
    logger.info("Running Replicate model: %s", model)
    logger.debug("Input: %s", input_data)
    output = replicate.run(model, input=input_data)
    logger.info("Model %s completed.", model)
    return output


async def _run_model_async(model: str, input_data: dict) -> Any:
    """Run a Replicate model in a thread executor to avoid blocking the event loop."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run_model, model, input_data)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def transcribe_whisper_large(audio_path: str) -> Dict[str, Any]:
    """Transcribe audio using Whisper Large V3 on Replicate for high accuracy.

    Uses the ``vaibhavs10/incredibly-fast-whisper`` model which provides
    word-level timestamps with excellent accuracy.

    Parameters
    ----------
    audio_path : str
        Path to an audio file (WAV, MP3, etc.).

    Returns
    -------
    dict
        Transcription result with keys:
        - ``text`` (str) -- full transcription text
        - ``chunks`` (list) -- word/segment-level timestamps
    """
    path = Path(audio_path)
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    try:
        output = await _run_model_async(
            "vaibhavs10/incredibly-fast-whisper:3ab86df6c8f54c11309d4d1f930ac292bad43ace52d10c80d87eb258b3c9f79c",
            {
                "audio": open(audio_path, "rb"),
                "task": "transcribe",
                "timestamp": "word",
                "batch_size": 64,
            },
        )

        # Normalize the output into a consistent format
        if isinstance(output, dict):
            result = {
                "text": output.get("text", ""),
                "chunks": output.get("chunks", []),
            }
        else:
            result = {"text": str(output), "chunks": []}

        logger.info(
            "Whisper Large transcription complete: %d characters, %d chunks.",
            len(result["text"]),
            len(result["chunks"]),
        )
        return result

    except Exception:
        logger.exception("Failed to transcribe with Whisper Large on Replicate")
        raise


async def remove_background_video(
    video_path: str,
    output_path: Optional[str] = None,
) -> str:
    """Remove background from video frames using Robust Video Matting.

    Parameters
    ----------
    video_path : str
        Path to the input video.
    output_path : str, optional
        Where to save the result.

    Returns
    -------
    str
        Path to the video with background removed (alpha matte).
    """
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        output = await _run_model_async(
            "arielreplicate/robust_video_matting:73d2128a371922d5d1abf0712a1d974be0e4e2358cc1218e4e34714767232bac",
            {
                "input_video": open(video_path, "rb"),
            },
        )

        # The model returns a URL to the processed video
        if isinstance(output, str):
            video_url = output
        elif hasattr(output, "url"):
            video_url = output.url
        elif isinstance(output, list) and len(output) > 0:
            video_url = str(output[0])
        else:
            raise RuntimeError(f"Unexpected output format from Robust Video Matting: {output}")

        await _download_file(video_url, output_path)
        logger.info("Video background removed, saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to remove video background with Replicate")
        raise


async def detect_faces(image_path: str) -> List[Dict[str, Any]]:
    """Detect faces in an image for smart cropping decisions.

    Parameters
    ----------
    image_path : str
        Path to the image file.

    Returns
    -------
    list[dict]
        List of detected faces, each with bounding box keys:
        - ``x`` (int) -- left coordinate
        - ``y`` (int) -- top coordinate
        - ``width`` (int) -- box width
        - ``height`` (int) -- box height
        - ``confidence`` (float) -- detection confidence
    """
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {image_path}")

    try:
        output = await _run_model_async(
            "daanelson/facelandmarker:60c9e8b0a44e517bbdc73e5c8e426e86af6bc8e0af1e39b1de0d4e8ad8a76bb6",
            {
                "image": open(image_path, "rb"),
            },
        )

        faces: List[Dict[str, Any]] = []

        if isinstance(output, list):
            for idx, face_data in enumerate(output):
                if isinstance(face_data, dict):
                    faces.append({
                        "x": face_data.get("x", 0),
                        "y": face_data.get("y", 0),
                        "width": face_data.get("width", 0),
                        "height": face_data.get("height", 0),
                        "confidence": face_data.get("confidence", 0.0),
                    })
                else:
                    # Some models return landmark arrays; wrap as a face entry
                    faces.append({
                        "x": 0,
                        "y": 0,
                        "width": 0,
                        "height": 0,
                        "confidence": 1.0,
                        "landmarks": face_data,
                    })
        elif isinstance(output, dict):
            # Single detection or structured output
            detections = output.get("faces", output.get("detections", [output]))
            for det in detections:
                if isinstance(det, dict):
                    faces.append({
                        "x": det.get("x", det.get("left", 0)),
                        "y": det.get("y", det.get("top", 0)),
                        "width": det.get("width", det.get("w", 0)),
                        "height": det.get("height", det.get("h", 0)),
                        "confidence": det.get("confidence", det.get("score", 0.0)),
                    })

        logger.info("Detected %d face(s) in %s", len(faces), image_path)
        return faces

    except Exception:
        logger.exception("Failed to detect faces with Replicate")
        raise


async def enhance_audio(
    audio_path: str,
    output_path: Optional[str] = None,
) -> str:
    """Clean and enhance audio by removing noise using Resemble Enhance.

    Parameters
    ----------
    audio_path : str
        Path to the input audio file.
    output_path : str, optional
        Where to save the enhanced audio.

    Returns
    -------
    str
        Path to the enhanced audio file.
    """
    path = Path(audio_path)
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    output_path = _ensure_output_path(output_path, ".wav")

    try:
        output = await _run_model_async(
            "lucataco/resemble-enhance:df24f71a3ca4919034e21b4a6444e1cfab1338b46a2a96e4405a5a1e69dab3a1",
            {
                "audio": open(audio_path, "rb"),
                "solver": "midpoint",
                "denoise": True,
                "nfe": 64,
            },
        )

        # The model returns a URL to the processed audio
        if isinstance(output, str):
            audio_url = output
        elif hasattr(output, "url"):
            audio_url = output.url
        elif isinstance(output, list) and len(output) > 0:
            audio_url = str(output[0])
        else:
            raise RuntimeError(f"Unexpected output format from Resemble Enhance: {output}")

        await _download_file(audio_url, output_path)
        logger.info("Audio enhanced and saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to enhance audio with Replicate")
        raise
