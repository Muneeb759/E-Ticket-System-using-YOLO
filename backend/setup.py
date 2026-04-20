# setup.py
# Run this once after installing requirements to verify the environment
# and pre-download all model weights.
#
# Usage:  python setup.py

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def check_python():
    v = sys.version_info
    assert v >= (3, 9), f"Python 3.9+ required. Got {v.major}.{v.minor}"
    print(f"  ✓ Python {v.major}.{v.minor}.{v.micro}")


def check_imports():
    required = [
        ("cv2",          "opencv-python"),
        ("numpy",        "numpy"),
        ("ultralytics",  "ultralytics"),
        ("easyocr",      "easyocr"),
        ("sqlalchemy",   "SQLAlchemy"),
        ("pyodbc",       "pyodbc"),
        ("streamlit",    "streamlit"),
        ("fastapi",      "fastapi"),
        ("plotly",       "plotly"),
        ("pandas",       "pandas"),
        ("loguru",       "loguru"),
    ]
    all_ok = True
    for mod, pkg in required:
        try:
            __import__(mod)
            print(f"  ✓ {pkg}")
        except ImportError:
            print(f"  ✗ {pkg}  ← run: pip install {pkg}")
            all_ok = False
    return all_ok


def init_database():
    from database.db import init_db
    from config.settings import DATABASE_NAME, SQL_SERVER
    init_db()
    print(f"  ✓ SQL Server database initialised: {DATABASE_NAME} on {SQL_SERVER}")


def download_vehicle_model():
    from pathlib import Path
    from config.settings import MODEL_DIR

    model_path = MODEL_DIR / "yolov8n.pt"

    # If already in models/ folder — skip download entirely
    if model_path.exists() and model_path.stat().st_size > 10_000:
        print(f"  ✓ Vehicle model found locally: {model_path}")
        return

    print("  yolov8n.pt not found in models/")
    print("  Attempting auto-download from ultralytics...")
    print("  (If this fails due to network block, see manual steps below)")
    try:
        from ultralytics import YOLO
        model = YOLO("yolov8n.pt")
        print("  ✓ Vehicle model downloaded and cached by ultralytics")
    except Exception as e:
        print(f"  ✗ Auto-download failed: {e}")
        print()
        print("  ── Manual download options ──────────────────────────────")
        print("  Option 1: Download on a different network or VPN:")
        print("    https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8n.pt")
        print("    → Save to: models/yolov8n.pt")
        print()
        print("  Option 2: Hugging Face mirror (usually not blocked):")
        print("    pip install huggingface_hub")
        print("    python -c \"from huggingface_hub import hf_hub_download; hf_hub_download(repo_id=\'Ultralytics/assets\', filename=\'yolov8n.pt\', local_dir=\'models\')\"")
        print()
        print("  Once the file is in models/, re-run setup.py")
        print("  ─────────────────────────────────────────────────────────")


def download_plate_model():
    from core.plate_detector import PlateDetector
    print("  Downloading license plate detection model ...")
    try:
        PlateDetector()
        print("  ✓ License plate model ready")
    except RuntimeError as e:
        print(f"  ⚠ {e}")
        print("    You can manually place a YOLO license plate .pt file in models/")


def check_easyocr():
    import easyocr
    from config.settings import OCR_LANGUAGES, OCR_GPU
    print(f"  Initialising EasyOCR (may download ~100 MB language model) ...")
    reader = easyocr.Reader(OCR_LANGUAGES, gpu=OCR_GPU)
    print("  ✓ EasyOCR ready")


def ensure_dirs():
    from config.settings import VIDEO_DIR, OUTPUT_DIR, LOG_DIR, MODEL_DIR
    for d in [VIDEO_DIR, OUTPUT_DIR, LOG_DIR, MODEL_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    print("  ✓ Data directories created")


if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("  Smart City Traffic Monitor — Environment Setup")
    print("=" * 55)

    print("\n[1/6] Python version")
    check_python()

    print("\n[2/6] Required packages")
    ok = check_imports()
    if not ok:
        print("\n  Run:  pip install -r requirements.txt\n")
        sys.exit(1)

    print("\n[3/6] Directories")
    ensure_dirs()

    print("\n[4/6] Database")
    init_database()

    print("\n[5/6] YOLOv8 vehicle model (COCO)")
    download_vehicle_model()

    print("\n[6/6] EasyOCR language model")
    check_easyocr()

    print("\n" + "=" * 55)
    print("  ✅ Setup complete!")
    print("=" * 55)
    print("""
Next steps:
  1. Add video files to:  data/videos/

  2. Run the dashboard:
       streamlit run dashboard/app.py

  3. Or run CLI (headless):
       python main.py --video data/videos/your_file.mp4

  4. Optional — start REST API:
       python api/main.py
       → http://localhost:8000/docs
""")