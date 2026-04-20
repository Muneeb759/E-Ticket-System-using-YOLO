# backend/scripts/download_model.py
import sys
from pathlib import Path
from huggingface_hub import hf_hub_download
from loguru import logger

# Add backend to path to import settings
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.settings import MODEL_DIR

def download_plate_model(filename="license-plate-finetune-v1m.pt"):
    repo_id = "morsetechlab/yolov11-license-plate-detection"
    
    logger.info(f"Downloading {filename} from {repo_id}...")
    
    try:
        downloaded_path = hf_hub_download(
            repo_id=repo_id,
            filename=filename,
            local_dir=MODEL_DIR,
            local_dir_use_symlinks=False
        )
        logger.success(f"Successfully downloaded model to: {downloaded_path}")
        return downloaded_path
    except Exception as e:
        logger.error(f"Failed to download model: {e}")
        return None

if __name__ == "__main__":
    download_plate_model()
