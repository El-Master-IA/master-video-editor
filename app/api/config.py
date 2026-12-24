"""
Configuration loader for the video editor API.

Reads settings from config.yaml and environment variables.
Environment variables take precedence over config.yaml values.
"""

import os
import logging
import shutil
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).parent / "config.yaml"
_cache: Optional[dict] = None

# FFmpeg/FFprobe: FFMPEG_PATH / FFPROBE_PATH in .env, or whatever is on PATH.
FFMPEG = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = os.environ.get("FFPROBE_PATH") or shutil.which("ffprobe") or "ffprobe"


def _load_yaml() -> dict:
    """Load config.yaml if it exists, returning an empty dict otherwise."""
    if _CONFIG_PATH.is_file():
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
                return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Failed to read %s: %s", _CONFIG_PATH, exc)
    return {}


def _build_config() -> dict:
    """Merge YAML config with environment variables (env wins)."""
    cfg = _load_yaml()

    # Map yaml api_keys section to flat key names
    _yaml_to_env = {
        "google": "GOOGLE_API_KEY",
        "openai": "OPENAI_API_KEY",
        "elevenlabs": "ELEVENLABS_API_KEY",
        "pexels": "PEXELS_API_KEY",
        "pixabay": "PIXABAY_API_KEY",
        "fal": "FAL_KEY",
        "replicate": "REPLICATE_API_TOKEN",
    }
    yaml_keys = cfg.get("api_keys", {})
    if isinstance(yaml_keys, dict):
        for yaml_name, env_name in _yaml_to_env.items():
            val = yaml_keys.get(yaml_name, "")
            if val and not val.startswith("YOUR_"):
                cfg[env_name] = val

    # Env vars always override yaml
    _key_names = list(_yaml_to_env.values())
    for key in _key_names:
        env_val = os.environ.get(key)
        if env_val is not None:
            cfg[key] = env_val
        # Ensure the key exists even if empty
        cfg.setdefault(key, "")

    # General settings with defaults
    cfg.setdefault("output_format", "mp4")
    cfg.setdefault("default_quality", "high")
    cfg.setdefault("temp_dir", str(Path(__file__).parent / "tmp"))
    cfg.setdefault("log_level", "INFO")

    return cfg


def get_config() -> dict:
    """Return the merged configuration dictionary (cached after first call)."""
    global _cache
    if _cache is None:
        _cache = _build_config()
        logger.debug("Configuration loaded.")
    return _cache


def get(key: str, default: Any = None) -> Any:
    """Convenience helper -- get a single config value."""
    return get_config().get(key, default)


def get_api_key(name: str) -> str:
    """
    Return an API key or raise if it is missing / empty.

    Parameters
    ----------
    name : str
        One of GOOGLE_API_KEY, OPENAI_API_KEY, ELEVENLABS_API_KEY, PEXELS_API_KEY,
        FAL_KEY, REPLICATE_API_TOKEN.

    Raises
    ------
    ValueError
        If the key is not set.
    """
    value = get(name, "")
    if not value:
        raise ValueError(
            f"{name} is not configured. Set it as an environment variable "
            f"or in {_CONFIG_PATH}."
        )
    return value


def sin_llm() -> bool:
    """Modo sin LLM: sin GOOGLE_API_KEY, o forzado con EDITOR_SIN_LLM=1. El pipeline usa reglas en vez de Gemini."""
    forzado = os.environ.get("EDITOR_SIN_LLM", "").strip().lower() in ("1", "true", "si", "sí", "yes")
    clave = (os.environ.get("GOOGLE_API_KEY") or get("GOOGLE_API_KEY", "") or "").strip()
    return forzado or not clave or clave.startswith("tu_")


def reload() -> dict:
    """Force-reload configuration (useful after changing env vars at runtime)."""
    global _cache
    _cache = None
    return get_config()
