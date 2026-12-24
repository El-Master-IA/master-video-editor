"""
Image and video generation / stock search service.

Combines OpenAI DALL-E for AI-generated B-roll images with the Pexels API
for free stock photos and videos.
"""

import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Optional

import httpx
import openai

from . import config

logger = logging.getLogger(__name__)

_PEXELS_BASE = "https://api.pexels.com"


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _openai_client() -> openai.OpenAI:
    """Return a configured OpenAI client."""
    return openai.OpenAI(api_key=config.get_api_key("OPENAI_API_KEY"))


def _pexels_headers() -> dict:
    """Return auth headers for the Pexels API."""
    return {"Authorization": config.get_api_key("PEXELS_API_KEY")}


def _output_dir() -> str:
    out = config.get("temp_dir", os.path.join(tempfile.gettempdir(), "video-editor"))
    os.makedirs(out, exist_ok=True)
    return out


def _download_file(url: str, dest: str, headers: Optional[dict] = None) -> str:
    """Stream-download *url* to *dest* and return *dest*."""
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        with client.stream("GET", url, headers=headers) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=8192):
                    fh.write(chunk)
    return dest


# --------------------------------------------------------------------------- #
#  DALL-E B-roll image generation
# --------------------------------------------------------------------------- #

def generate_broll_image(prompt: str, output_path: Optional[str] = None) -> str:
    """
    Generate a B-roll image with OpenAI DALL-E.

    Parameters
    ----------
    prompt : str
        Description of the image to generate (e.g., "aerial view of a
        city at sunset, cinematic lighting").
    output_path : str, optional
        Where to save the image.  A temp path is used when omitted.

    Returns
    -------
    str
        Absolute path to the saved PNG image.

    Raises
    ------
    openai.OpenAIError
        On API failures.
    """
    client = _openai_client()

    logger.info("Generating DALL-E image: '%.80s' ...", prompt)
    response = client.images.generate(
        model="dall-e-3",
        prompt=prompt,
        n=1,
        size="1792x1024",  # widescreen, good for video B-roll
        quality="hd",
        response_format="url",
    )

    image_url = response.data[0].url

    if output_path is None:
        output_path = os.path.join(_output_dir(), f"broll_{uuid.uuid4().hex[:8]}.png")

    _download_file(image_url, output_path)
    logger.info("DALL-E image saved to %s", output_path)
    return output_path


# --------------------------------------------------------------------------- #
#  Pexels stock video search
# --------------------------------------------------------------------------- #

def search_stock_video(
    query: str,
    output_path: Optional[str] = None,
    orientation: str = "landscape",
    per_page: int = 1,
) -> str:
    """
    Search the Pexels Videos API and download the first result.

    Parameters
    ----------
    query : str
        Search terms (e.g., "ocean waves").
    output_path : str, optional
        Where to save the video.
    orientation : str
        ``landscape``, ``portrait``, or ``square``.
    per_page : int
        Number of results to fetch (only the first is downloaded).

    Returns
    -------
    str
        Absolute path to the downloaded video file.

    Raises
    ------
    RuntimeError
        If no results are found or the API call fails.
    """
    url = f"{_PEXELS_BASE}/videos/search"
    params = {
        "query": query,
        "orientation": orientation,
        "per_page": per_page,
    }
    headers = _pexels_headers()

    logger.info("Searching Pexels videos: '%s' ...", query)

    with httpx.Client(timeout=30) as client:
        resp = client.get(url, params=params, headers=headers)

    if resp.status_code >= 400:
        raise RuntimeError(f"Pexels video search failed ({resp.status_code}): {resp.text[:300]}")

    data = resp.json()
    videos = data.get("videos", [])
    if not videos:
        raise RuntimeError(f"No Pexels video results for query: '{query}'")

    # Pick the HD file from the first result
    video_files = videos[0].get("video_files", [])
    # Prefer HD quality
    chosen = None
    for vf in video_files:
        if vf.get("quality") == "hd":
            chosen = vf
            break
    if chosen is None and video_files:
        chosen = video_files[0]
    if chosen is None:
        raise RuntimeError("Pexels returned a video entry with no downloadable files.")

    download_url = chosen["link"]

    if output_path is None:
        output_path = os.path.join(_output_dir(), f"stock_{uuid.uuid4().hex[:8]}.mp4")

    logger.info("Downloading Pexels video (%s) ...", chosen.get("quality", "?"))
    _download_file(download_url, output_path)
    logger.info("Stock video saved to %s", output_path)
    return output_path


# --------------------------------------------------------------------------- #
#  Pexels stock image search
# --------------------------------------------------------------------------- #

def search_stock_image(
    query: str,
    output_path: Optional[str] = None,
    orientation: str = "landscape",
    per_page: int = 1,
) -> str:
    """
    Search the Pexels Photos API and download the first result.

    Parameters
    ----------
    query : str
        Search terms (e.g., "mountain sunrise").
    output_path : str, optional
        Where to save the image.
    orientation : str
        ``landscape``, ``portrait``, or ``square``.
    per_page : int
        Number of results to fetch (only the first is downloaded).

    Returns
    -------
    str
        Absolute path to the downloaded image file.

    Raises
    ------
    RuntimeError
        If no results are found or the API call fails.
    """
    url = f"{_PEXELS_BASE}/v1/search"
    params = {
        "query": query,
        "orientation": orientation,
        "per_page": per_page,
    }
    headers = _pexels_headers()

    logger.info("Searching Pexels photos: '%s' ...", query)

    with httpx.Client(timeout=30) as client:
        resp = client.get(url, params=params, headers=headers)

    if resp.status_code >= 400:
        raise RuntimeError(f"Pexels photo search failed ({resp.status_code}): {resp.text[:300]}")

    data = resp.json()
    photos = data.get("photos", [])
    if not photos:
        raise RuntimeError(f"No Pexels photo results for query: '{query}'")

    # Use the "large2x" size for high quality
    photo = photos[0]
    image_url = photo.get("src", {}).get("large2x") or photo.get("src", {}).get("original")
    if not image_url:
        raise RuntimeError("Pexels returned a photo with no downloadable URL.")

    if output_path is None:
        ext = "jpeg"
        output_path = os.path.join(_output_dir(), f"stock_{uuid.uuid4().hex[:8]}.{ext}")

    logger.info("Downloading Pexels photo ...")
    _download_file(image_url, output_path)
    logger.info("Stock image saved to %s", output_path)
    return output_path


# --------------------------------------------------------------------------- #
#  Pixabay stock video search (fallback)
# --------------------------------------------------------------------------- #

_PIXABAY_VIDEO_BASE = "https://pixabay.com/api/videos/"


def search_pixabay_video(
    query: str,
    output_path: Optional[str] = None,
    per_page: int = 1,
) -> str:
    """
    Search the Pixabay Videos API and download the first result.

    This serves as a fallback when Pexels does not return results.

    Parameters
    ----------
    query : str
        Search terms (e.g., "ocean waves").
    output_path : str, optional
        Where to save the video.
    per_page : int
        Number of results to fetch (only the first is downloaded).

    Returns
    -------
    str
        Absolute path to the downloaded video file.

    Raises
    ------
    RuntimeError
        If the API key is not set, no results are found, or the download fails.
    """
    api_key = config.get_api_key("PIXABAY_API_KEY")
    if not api_key:
        raise RuntimeError(
            "PIXABAY_API_KEY is not configured. Set it in config.yaml or as an "
            "environment variable."
        )

    params = {
        "key": api_key,
        "q": query,
        "per_page": per_page,
    }

    logger.info("Searching Pixabay videos: '%s' ...", query)

    with httpx.Client(timeout=30) as client:
        resp = client.get(_PIXABAY_VIDEO_BASE, params=params)

    if resp.status_code >= 400:
        raise RuntimeError(
            f"Pixabay video search failed ({resp.status_code}): {resp.text[:300]}"
        )

    data = resp.json()
    hits = data.get("hits", [])
    if not hits:
        raise RuntimeError(f"No Pixabay video results for query: '{query}'")

    # Pick the "large" quality video from the first hit
    video_entry = hits[0]
    videos_dict = video_entry.get("videos", {})
    large_video = videos_dict.get("large", {})
    download_url = large_video.get("url")

    if not download_url:
        # Fall back to medium if large is unavailable
        medium_video = videos_dict.get("medium", {})
        download_url = medium_video.get("url")

    if not download_url:
        raise RuntimeError("Pixabay returned a video entry with no downloadable files.")

    if output_path is None:
        output_path = os.path.join(_output_dir(), f"pixabay_{uuid.uuid4().hex[:8]}.mp4")

    logger.info("Downloading Pixabay video ...")
    _download_file(download_url, output_path)
    logger.info("Pixabay stock video saved to %s", output_path)
    return output_path


# --------------------------------------------------------------------------- #
#  Smart stock video search (Pexels -> Pixabay fallback)
# --------------------------------------------------------------------------- #

def search_stock_video_smart(
    query: str,
    output_path: Optional[str] = None,
) -> str:
    """
    Search for stock video, trying Pexels first and falling back to Pixabay.

    Parameters
    ----------
    query : str
        Search terms (e.g., "ocean waves").
    output_path : str, optional
        Where to save the video.

    Returns
    -------
    str
        Absolute path to the downloaded video file.

    Raises
    ------
    RuntimeError
        If both Pexels and Pixabay fail.
    """
    # Try Pexels first
    try:
        logger.info("Smart stock search: trying Pexels for '%s' ...", query)
        return search_stock_video(query=query, output_path=output_path)
    except Exception as pexels_err:
        logger.warning("Pexels search failed: %s. Falling back to Pixabay.", pexels_err)

    # Fallback to Pixabay
    try:
        logger.info("Smart stock search: trying Pixabay for '%s' ...", query)
        return search_pixabay_video(query=query, output_path=output_path)
    except Exception as pixabay_err:
        raise RuntimeError(
            f"All stock video sources failed for query: '{query}'. "
            f"Pexels error: {pexels_err}; Pixabay error: {pixabay_err}"
        ) from pixabay_err
