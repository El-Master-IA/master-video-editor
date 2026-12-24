"""
Gemini Vision service -- video analysis powered by Google Generative AI.

Uses the ``google-generativeai`` package to upload videos to Gemini 2.5 Pro
and extract structured scene data, timestamps, cut points, emotional peaks,
and B-roll suggestions.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import google.generativeai as genai

from . import config

logger = logging.getLogger(__name__)

_MODEL_NAME = os.environ.get("GEMINI_MODEL", "models/gemini-2.5-flash")


def _configure() -> None:
    """Configure the SDK with the Google API key."""
    api_key = config.get_api_key("GOOGLE_API_KEY")
    genai.configure(api_key=api_key)


def _upload_and_wait(video_path: str) -> Any:
    """Upload a video file and block until processing is complete."""
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    logger.info("Uploading %s to Gemini ...", path.name)
    video_file = genai.upload_file(path=str(path))

    # Poll until the file is ready (state == "ACTIVE")
    while video_file.state.name == "PROCESSING":
        logger.debug("File still processing, waiting 5 s ...")
        time.sleep(5)
        video_file = genai.get_file(video_file.name)

    if video_file.state.name == "FAILED":
        raise RuntimeError(f"Gemini file processing failed for {path.name}")

    logger.info("Upload complete -- file state: %s", video_file.state.name)
    return video_file


def analyze_video(
    video_path: str,
    prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Upload a video to Gemini 2.5 Pro and return a structured analysis.

    Parameters
    ----------
    video_path : str
        Path to the video file on disk.
    prompt : str, optional
        Custom prompt to send along with the video.  When *None* a default
        prompt is used that asks for scene descriptions, key moments,
        cut-point suggestions, emotional peaks, and B-roll ideas.

    Returns
    -------
    dict
        Parsed JSON with keys:
        - ``scenes``          -- list of scene descriptions with start/end times
        - ``key_moments``     -- notable moments with timestamps
        - ``cut_points``      -- suggested edit points (~every 3 s)
        - ``emotional_peaks`` -- high-emotion timestamps
        - ``broll_suggestions``-- B-roll keywords per segment
    """
    _configure()
    video_file = _upload_and_wait(video_path)

    if prompt is None:
        prompt = (
            "Analyze this video in detail and return a JSON object with the "
            "following keys:\n"
            "1. \"scenes\": an array of objects, each with \"start\" (seconds), "
            "\"end\" (seconds), and \"description\" (string).\n"
            "2. \"key_moments\": an array of objects with \"timestamp\" (seconds) "
            "and \"description\".\n"
            "3. \"cut_points\": an array of suggested cut-point timestamps "
            "(in seconds), roughly every 3 seconds, aligned to natural "
            "transitions.\n"
            "4. \"emotional_peaks\": an array of objects with \"timestamp\" "
            "(seconds), \"emotion\" (string), and \"intensity\" (1-10).\n"
            "5. \"broll_suggestions\": an array of objects with \"start\" "
            "(seconds), \"end\" (seconds), and \"keywords\" (array of search "
            "terms suitable for finding stock B-roll footage).\n\n"
            "Return ONLY valid JSON, no markdown fences."
        )

    model = genai.GenerativeModel(model_name=_MODEL_NAME)
    logger.info("Sending analysis prompt to %s ...", _MODEL_NAME)
    response = model.generate_content([video_file, prompt])

    # Try to parse JSON from the response text
    text = response.text.strip()
    # Strip markdown code fences if the model added them anyway
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    text = text.strip()

    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        logger.error("Gemini returned non-JSON response: %.300s", text)
        result = {"raw_response": text}

    return result


def get_scene_timestamps(video_path: str) -> List[Dict[str, Any]]:
    """
    Get scene-change timestamps from a video.

    Parameters
    ----------
    video_path : str
        Path to the video file.

    Returns
    -------
    list[dict]
        Each dict has ``start``, ``end``, and ``description`` keys.
    """
    _configure()
    video_file = _upload_and_wait(video_path)

    prompt = (
        "Identify every distinct scene in this video.  For each scene "
        "return a JSON array of objects with \"start\" (seconds), "
        "\"end\" (seconds), and \"description\" (short string).  "
        "Return ONLY valid JSON, no markdown fences."
    )

    model = genai.GenerativeModel(model_name=_MODEL_NAME)
    response = model.generate_content([video_file, prompt])
    text = response.text.strip().strip("`").strip()
    if text.lower().startswith("json"):
        text = text[4:].strip()

    try:
        scenes = json.loads(text)
    except json.JSONDecodeError:
        logger.error("Could not parse scene timestamps: %.300s", text)
        scenes = []

    return scenes


def suggest_broll_keywords(video_path: str) -> List[Dict[str, Any]]:
    """
    Suggest B-roll search keywords for each segment of a video.

    Parameters
    ----------
    video_path : str
        Path to the video file.

    Returns
    -------
    list[dict]
        Each dict has ``start``, ``end``, and ``keywords`` (list of str).
    """
    _configure()
    video_file = _upload_and_wait(video_path)

    prompt = (
        "Watch this video and for each ~3-second segment suggest stock "
        "footage search keywords that would make good B-roll.  Return a "
        "JSON array of objects with \"start\" (seconds), \"end\" (seconds), "
        "and \"keywords\" (array of strings).  "
        "Return ONLY valid JSON, no markdown fences."
    )

    model = genai.GenerativeModel(model_name=_MODEL_NAME)
    response = model.generate_content([video_file, prompt])
    text = response.text.strip().strip("`").strip()
    if text.lower().startswith("json"):
        text = text[4:].strip()

    try:
        suggestions = json.loads(text)
    except json.JSONDecodeError:
        logger.error("Could not parse B-roll suggestions: %.300s", text)
        suggestions = []

    return suggestions
