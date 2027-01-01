# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.


import shutil
from pathlib import Path

from asian import logger


def ensure_dirs():
    """
    Ensure that the necessary directories exist.
    """
    if not shutil.which("deno") or not shutil.which("ffmpeg"):
        raise RuntimeError("Deno and FFmpeg must be installed and accessible in the system PATH.")

    for dir in ["cache", "downloads"]:
        Path(dir).mkdir(parents=True, exist_ok=True)
    logger.info("Cache directories updated.")
