"""
Text-to-Speech and Sound Effects service -- powered by ElevenLabs.

Provides voiceover generation, sound-effect generation, and voice listing
via the ElevenLabs REST API.
"""

import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from . import config

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.elevenlabs.io/v1"
_DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # "Rachel" -- a built-in ElevenLabs voice


def _headers() -> Dict[str, str]:
    """Return common request headers including the API key."""
    api_key = config.get_api_key("ELEVENLABS_API_KEY")
    return {
        "xi-api-key": api_key,
        "Accept": "application/json",
    }


def _output_dir() -> str:
    """Ensure and return the temp/output directory."""
    out = config.get("temp_dir", os.path.join(tempfile.gettempdir(), "video-editor"))
    os.makedirs(out, exist_ok=True)
    return out


# --------------------------------------------------------------------------- #
#  Voiceover
# --------------------------------------------------------------------------- #

def generate_voiceover(
    text: str,
    voice_id: Optional[str] = None,
    output_path: Optional[str] = None,
) -> str:
    """
    Generate speech audio from text using ElevenLabs TTS.

    Parameters
    ----------
    text : str
        The text to speak.
    voice_id : str, optional
        ElevenLabs voice ID.  Defaults to the built-in *Rachel* voice.
    output_path : str, optional
        Where to save the resulting MP3.  A temp path is generated when
        omitted.

    Returns
    -------
    str
        Absolute path to the generated audio file.

    Raises
    ------
    RuntimeError
        If the API returns a non-2xx status.
    """
    voice_id = voice_id or _DEFAULT_VOICE_ID
    url = f"{_BASE_URL}/text-to-speech/{voice_id}"

    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
        },
    }

    headers = _headers()
    headers["Content-Type"] = "application/json"

    logger.info("Generating voiceover (%d chars, voice=%s) ...", len(text), voice_id)

    with httpx.Client(timeout=120) as client:
        resp = client.post(url, json=payload, headers=headers)

    if resp.status_code >= 400:
        logger.error("ElevenLabs TTS error %d: %s", resp.status_code, resp.text[:500])
        raise RuntimeError(
            f"ElevenLabs TTS failed ({resp.status_code}): {resp.text[:300]}"
        )

    if output_path is None:
        output_path = os.path.join(_output_dir(), f"voiceover_{uuid.uuid4().hex[:8]}.mp3")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as fh:
        fh.write(resp.content)

    logger.info("Voiceover saved to %s (%d bytes).", output_path, len(resp.content))
    return output_path


# --------------------------------------------------------------------------- #
#  Sound Effects
# --------------------------------------------------------------------------- #

def generate_sfx(
    description: str,
    duration: float = 2.0,
    output_path: Optional[str] = None,
) -> str:
    """
    Generate a sound effect from a text description using ElevenLabs SFX API.

    Parameters
    ----------
    description : str
        Natural-language description of the desired sound effect
        (e.g., "thunder rumble", "crowd cheering").
    duration : float
        Approximate duration in seconds (default 2).
    output_path : str, optional
        Where to save the audio file.

    Returns
    -------
    str
        Absolute path to the generated audio file.

    Raises
    ------
    RuntimeError
        If the API returns a non-2xx status.
    """
    url = f"{_BASE_URL}/sound-generation"

    payload = {
        "text": description,
        "duration_seconds": duration,
    }

    headers = _headers()
    headers["Content-Type"] = "application/json"

    logger.info("Generating SFX: '%s' (%.1f s) ...", description, duration)

    with httpx.Client(timeout=120) as client:
        resp = client.post(url, json=payload, headers=headers)

    if resp.status_code >= 400:
        logger.error("ElevenLabs SFX error %d: %s", resp.status_code, resp.text[:500])
        raise RuntimeError(
            f"ElevenLabs SFX failed ({resp.status_code}): {resp.text[:300]}"
        )

    if output_path is None:
        output_path = os.path.join(_output_dir(), f"sfx_{uuid.uuid4().hex[:8]}.mp3")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as fh:
        fh.write(resp.content)

    logger.info("SFX saved to %s (%d bytes).", output_path, len(resp.content))
    return output_path


# --------------------------------------------------------------------------- #
#  Voice listing
# --------------------------------------------------------------------------- #

def list_voices() -> List[Dict[str, Any]]:
    """
    List all voices available on the ElevenLabs account.

    Returns
    -------
    list[dict]
        Each dict contains at least ``voice_id``, ``name``, and ``category``.
    """
    url = f"{_BASE_URL}/voices"
    logger.info("Fetching voice list ...")

    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers=_headers())

    if resp.status_code >= 400:
        logger.error("ElevenLabs voices error %d: %s", resp.status_code, resp.text[:500])
        raise RuntimeError(
            f"ElevenLabs voices listing failed ({resp.status_code}): {resp.text[:300]}"
        )

    data = resp.json()
    voices = data.get("voices", [])
    logger.info("Found %d voices.", len(voices))

    return [
        {
            "voice_id": v.get("voice_id"),
            "name": v.get("name"),
            "category": v.get("category"),
            "labels": v.get("labels", {}),
        }
        for v in voices
    ]
