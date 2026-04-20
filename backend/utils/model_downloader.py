# utils/model_downloader.py
# Downloads required model weights on first run

import urllib.request
import hashlib
from pathlib import Path
from loguru import logger


def download_file(url: str, dest: Path, min_size_bytes: int = 10_000) -> bool:
    """
    Download a file from url to dest.
    Returns True if successful, False otherwise.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists() and dest.stat().st_size >= min_size_bytes:
        logger.info(f"Model already exists: {dest}")
        return True

    logger.info(f"Downloading {dest.name} from {url} ...")
    try:
        urllib.request.urlretrieve(url, str(dest))
        if dest.stat().st_size >= min_size_bytes:
            logger.success(f"Downloaded: {dest}")
            return True
        else:
            logger.error(f"Downloaded file too small — may be corrupt: {dest}")
            dest.unlink(missing_ok=True)
            return False
    except Exception as e:
        logger.error(f"Download failed: {e}")
        return False


def ensure_yolov8_vehicle_model(model_name: str = "yolov8n.pt") -> str:
    """
    Ultralytics auto-downloads YOLO COCO models on first use.
    This function just validates the name is acceptable.
    """
    valid = ["yolov8n.pt", "yolov8s.pt", "yolov8m.pt", "yolov8l.pt", "yolov8x.pt"]
    if model_name not in valid:
        raise ValueError(f"Unknown model: {model_name}. Choose from {valid}")
    logger.info(f"YOLO model '{model_name}' will be auto-downloaded by ultralytics on first use.")
    return model_name
