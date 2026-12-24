"""
Gemini video and image generation -- Veo 3.1 and Imagen 4.

Uses the ``google-genai`` SDK (``from google import genai``) to access
Google's generative video and image models.
"""

import logging
import time
from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types

from . import config

logger = logging.getLogger(__name__)


def generate_video_veo(
    prompt: str,
    output_path: str,
    duration: int = 8,
    aspect_ratio: str = "16:9",
) -> str:
    """Generate a video with Veo 3.1 via the Google GenAI SDK.

    Parameters
    ----------
    prompt : str
        Description of the desired video content.
    output_path : str
        Where to save the generated video file.
    duration : int
        Desired duration in seconds (default 8).
    aspect_ratio : str
        Aspect ratio string, e.g. ``"16:9"`` (default).

    Returns
    -------
    str
        *output_path* after the video has been saved.

    Raises
    ------
    RuntimeError
        If video generation fails or no video is returned.
    """
    api_key = config.get_api_key("GOOGLE_API_KEY")
    client = genai.Client(api_key=api_key)

    logger.info(
        "Generating Veo 3.1 video (duration=%ds, ar=%s): '%.80s' ...",
        duration, aspect_ratio, prompt,
    )

    try:
        operation = client.models.generate_videos(
            model="veo-3.1-generate-preview",
            prompt=prompt,
            config=types.GenerateVideosConfig(aspect_ratio=aspect_ratio),
        )

        # Poll until the operation is done
        while not operation.done:
            logger.debug("Veo 3.1 generation in progress, polling ...")
            time.sleep(5)
            operation = client.operations.get(operation)

        generated_videos = operation.response.generated_videos
        if not generated_videos:
            raise RuntimeError("Veo 3.1 returned no generated videos.")

        video = generated_videos[0]
        client.files.download(file=video.video)
        video.video.save(output_path)

        logger.info("Veo 3.1 video saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate video with Veo 3.1")
        raise


def generate_image_gemini(
    prompt: str,
    output_path: str,
    num_images: int = 1,
) -> str:
    """Generate an image with Imagen 4 via the Google GenAI SDK.

    Parameters
    ----------
    prompt : str
        Description of the desired image.
    output_path : str
        Where to save the generated image file.
    num_images : int
        Number of images to generate (default 1).  Only the first is saved.

    Returns
    -------
    str
        *output_path* after the image has been saved.

    Raises
    ------
    RuntimeError
        If image generation fails or no image is returned.
    """
    api_key = config.get_api_key("GOOGLE_API_KEY")
    client = genai.Client(api_key=api_key)

    logger.info("Generating Imagen 4 image: '%.80s' ...", prompt)

    try:
        response = client.models.generate_images(
            model="imagen-4.0-generate-001",
            prompt=prompt,
            config=types.GenerateImagesConfig(number_of_images=num_images),
        )

        generated_images = response.generated_images
        if not generated_images:
            raise RuntimeError("Imagen 4 returned no generated images.")

        # Ensure the output directory exists
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        generated_images[0].image.save(output_path)
        logger.info("Imagen 4 image saved to %s", output_path)
        return output_path

    except Exception:
        logger.exception("Failed to generate image with Imagen 4")
        raise
