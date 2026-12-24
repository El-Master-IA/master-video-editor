"""
fal.ai AI Service -- video/image generation and processing.

Uses the ``fal-client`` package to access fal.ai's hosted models for
B-roll video/image generation, video upscaling, background removal,
music generation, and image-to-video conversion.
"""

import asyncio
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Optional

import fal_client
import httpx

from . import config

logger = logging.getLogger(__name__)


def _get_fal_key() -> str:
    """Return the FAL_KEY, raising if not configured."""
    return config.get_api_key("FAL_KEY")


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


def _upload_file(file_path: str) -> str:
    """Upload a local file to fal.ai storage and return its URL."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")
    url = fal_client.upload_file(str(path))
    logger.info("Uploaded %s -> %s", path.name, url)
    return url


async def _submit_and_wait(model: str, arguments: dict) -> dict:
    """Submit a request to a fal.ai model and wait for the result.

    Sets the FAL_KEY environment variable before calling fal_client so
    the SDK picks up the configured key.
    """
    os.environ["FAL_KEY"] = _get_fal_key()

    logger.info("Submitting request to %s ...", model)
    logger.debug("Arguments: %s", arguments)

    # fal_client.submit returns a request handle; .get() blocks until done.
    # We run the blocking call in a thread so the async caller is not blocked.
    def _run() -> dict:
        handle = fal_client.submit(model, arguments=arguments)
        result = handle.get()
        return result

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, _run)
    logger.info("Request to %s completed.", model)
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def generate_broll_video(
    prompt: str,
    duration: int = 4,
    output_path: Optional[str] = None,
) -> str:
    """Generate a B-roll video clip using Kling via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    duration : int
        Desired duration in seconds (default 4).
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        result = await _submit_and_wait(
            "fal-ai/kling-video/v2/master",
            {
                "prompt": prompt,
                "duration": str(duration),
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in fal.ai response: {result}")

        await _download_file(video_url, output_path)
        logger.info("B-roll video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate B-roll video with fal.ai")
        raise


async def generate_broll_image(
    prompt: str,
    output_path: Optional[str] = None,
) -> str:
    """Generate a B-roll image using FLUX Schnell via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired image.
    output_path : str, optional
        Where to save the image.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded image file.
    """
    output_path = _ensure_output_path(output_path, ".png")

    try:
        result = await _submit_and_wait(
            "fal-ai/flux/schnell",
            {
                "prompt": prompt,
                "image_size": "landscape_16_9",
                "num_images": 1,
            },
        )

        images = result.get("images", [])
        if not images:
            raise RuntimeError(f"No images in fal.ai response: {result}")

        image_url = images[0].get("url")
        if not image_url:
            raise RuntimeError(f"No image URL in fal.ai response: {images[0]}")

        await _download_file(image_url, output_path)
        logger.info("B-roll image saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate B-roll image with fal.ai")
        raise


async def upscale_video(
    video_path: str,
    output_path: Optional[str] = None,
) -> str:
    """Upscale a video to higher resolution using fal.ai.

    Parameters
    ----------
    video_path : str
        Path to the input video.
    output_path : str, optional
        Where to save the upscaled video.

    Returns
    -------
    str
        Path to the upscaled video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        video_url = _upload_file(video_path)

        result = await _submit_and_wait(
            "fal-ai/video-upscaler",
            {
                "video_url": video_url,
            },
        )

        upscaled_url = result.get("video", {}).get("url")
        if not upscaled_url:
            raise RuntimeError(f"No video URL in upscale response: {result}")

        await _download_file(upscaled_url, output_path)
        logger.info("Upscaled video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to upscale video with fal.ai")
        raise


async def remove_background(
    image_path: str,
    output_path: Optional[str] = None,
) -> str:
    """Remove background from an image using fal.ai RMBG model.

    Parameters
    ----------
    image_path : str
        Path to the input image.
    output_path : str, optional
        Where to save the result.

    Returns
    -------
    str
        Path to the image with background removed.
    """
    output_path = _ensure_output_path(output_path, ".png")

    try:
        image_url = _upload_file(image_path)

        result = await _submit_and_wait(
            "fal-ai/bria/rmbg",
            {
                "image_url": image_url,
            },
        )

        result_url = result.get("image", {}).get("url")
        if not result_url:
            raise RuntimeError(f"No image URL in RMBG response: {result}")

        await _download_file(result_url, output_path)
        logger.info("Background removed, saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to remove background with fal.ai")
        raise


async def generate_music(
    prompt: str,
    duration: int = 30,
    output_path: Optional[str] = None,
) -> str:
    """Generate background music using Stable Audio via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired music style/mood.
    duration : int
        Desired duration in seconds (default 30).
    output_path : str, optional
        Where to save the audio file.

    Returns
    -------
    str
        Path to the generated audio file.
    """
    output_path = _ensure_output_path(output_path, ".wav")

    try:
        result = await _submit_and_wait(
            "fal-ai/stable-audio",
            {
                "prompt": prompt,
                "seconds_total": duration,
            },
        )

        audio_url = result.get("audio_file", {}).get("url")
        if not audio_url:
            raise RuntimeError(f"No audio URL in Stable Audio response: {result}")

        await _download_file(audio_url, output_path)
        logger.info("Generated music saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate music with fal.ai")
        raise


async def image_to_video(
    image_path: str,
    prompt: str,
    output_path: Optional[str] = None,
) -> str:
    """Convert a still image to a short video clip using Kling via fal.ai.

    Parameters
    ----------
    image_path : str
        Path to the input image.
    prompt : str
        Description of the desired motion/animation.
    output_path : str, optional
        Where to save the video.

    Returns
    -------
    str
        Path to the generated video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        image_url = _upload_file(image_path)

        result = await _submit_and_wait(
            "fal-ai/kling-video/v2/master/image-to-video",
            {
                "prompt": prompt,
                "image_url": image_url,
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in image-to-video response: {result}")

        await _download_file(video_url, output_path)
        logger.info("Image-to-video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to convert image to video with fal.ai")
        raise


# ---------------------------------------------------------------------------
# Additional AI video generation models (B-roll)
# ---------------------------------------------------------------------------


async def generate_video_wan(
    prompt: str,
    duration: int = 5,
    output_path: Optional[str] = None,
) -> str:
    """Generate a video with Wan 2.2 (cheapest AI B-roll option) via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    duration : int
        Desired duration in seconds (default 5).
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        result = await _submit_and_wait(
            "fal-ai/wan-pro/text-to-video",
            {
                "prompt": prompt,
                "num_frames": duration * 24,
                "resolution": "720p",
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in Wan 2.2 response: {result}")

        await _download_file(video_url, output_path)
        logger.info("Wan 2.2 video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate video with Wan 2.2")
        raise


async def generate_video_minimax(
    prompt: str,
    output_path: Optional[str] = None,
) -> str:
    """Generate a video with MiniMax/Hailuo video-01 via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        result = await _submit_and_wait(
            "fal-ai/minimax/video-01",
            {
                "prompt": prompt,
                "prompt_optimizer": True,
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in MiniMax response: {result}")

        await _download_file(video_url, output_path)
        logger.info("MiniMax video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate video with MiniMax/Hailuo")
        raise


async def generate_video_veo3(
    prompt: str,
    duration: str = "8s",
    output_path: Optional[str] = None,
) -> str:
    """Generate a video with Veo 3 Fast via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    duration : str
        Desired duration as a string (e.g. ``"8s"``).
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        result = await _submit_and_wait(
            "fal-ai/veo3/fast",
            {
                "prompt": prompt,
                "duration": duration,
                "aspect_ratio": "16:9",
                "generate_audio": False,
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in Veo 3 response: {result}")

        await _download_file(video_url, output_path)
        logger.info("Veo 3 video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate video with Veo 3")
        raise


async def generate_video_kling3(
    prompt: str,
    duration: int = 5,
    output_path: Optional[str] = None,
) -> str:
    """Generate a video with Kling 3.0 Pro via fal.ai.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    duration : int
        Desired duration in seconds (default 5).
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.

    Returns
    -------
    str
        Path to the downloaded video file.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    try:
        result = await _submit_and_wait(
            "fal-ai/kling-video/v3/pro/text-to-video",
            {
                "prompt": prompt,
                "duration": str(duration),
            },
        )

        video_url = result.get("video", {}).get("url")
        if not video_url:
            raise RuntimeError(f"No video URL in Kling 3.0 response: {result}")

        await _download_file(video_url, output_path)
        logger.info("Kling 3.0 Pro video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate video with Kling 3.0 Pro")
        raise


# ---------------------------------------------------------------------------
# Smart B-roll generator (cheapest-first fallback chain)
# ---------------------------------------------------------------------------

# Model name -> generator function mapping (ordered cheapest to most expensive)
_BROLL_MODELS = {
    "wan": generate_video_wan,
    "minimax": generate_video_minimax,
    "kling3": generate_video_kling3,
    "veo3": generate_video_veo3,
}

_BROLL_ORDER = ["wan", "minimax", "kling3", "veo3"]


async def generate_ai_broll(
    prompt: str,
    output_path: Optional[str] = None,
    preferred_model: str = "wan",
) -> str:
    """Generate AI B-roll video, trying models in cost order with fallback.

    The *preferred_model* is tried first.  If it fails, the remaining models
    are attempted in order from cheapest to most expensive:
    ``wan -> minimax -> kling3 -> veo3``.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    output_path : str, optional
        Where to save the video.  A temp file is created when *None*.
    preferred_model : str
        Which model to try first (default ``"wan"``).  Must be one of
        ``wan``, ``minimax``, ``kling3``, ``veo3``.

    Returns
    -------
    str
        Path to the downloaded video file.

    Raises
    ------
    RuntimeError
        If all models fail.
    """
    output_path = _ensure_output_path(output_path, ".mp4")

    # Build the ordered list: preferred first, then remaining in cost order
    order = [preferred_model] if preferred_model in _BROLL_MODELS else []
    for name in _BROLL_ORDER:
        if name not in order:
            order.append(name)

    last_error: Optional[Exception] = None

    for model_name in order:
        gen_fn = _BROLL_MODELS[model_name]
        try:
            logger.info("Trying AI B-roll model '%s' for prompt: '%.60s'", model_name, prompt)
            path = await gen_fn(prompt=prompt, output_path=output_path)
            logger.info("AI B-roll generated successfully with '%s'", model_name)
            return path
        except Exception as exc:
            logger.warning("Model '%s' failed: %s", model_name, exc)
            last_error = exc

    raise RuntimeError(
        f"All AI B-roll models failed for prompt: '{prompt}'. Last error: {last_error}"
    )
