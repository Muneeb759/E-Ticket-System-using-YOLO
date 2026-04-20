# config/settings.py
# Central configuration for the Smart City Traffic System

import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
VIDEO_DIR = DATA_DIR / "videos"
OUTPUT_DIR = DATA_DIR / "outputs"
LOG_DIR = BASE_DIR / "logs"
MODEL_DIR = BASE_DIR / "models"

# Auto-create dirs
for d in [VIDEO_DIR, OUTPUT_DIR, LOG_DIR, MODEL_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── Database (SQL Server) ──────────────────────────────────────────────────
# Connection to localhost\SQLEXPRESS with Windows Authentication (local dev)
# Override via environment variables for Docker / production
SQL_SERVER    = os.getenv("SQL_SERVER", r"localhost\SQLEXPRESS")
DATABASE_NAME = os.getenv("DATABASE_NAME", "SmartCityTraffic")

# ODBC driver — try 18 first, fall back to 17
ODBC_DRIVER = os.getenv("ODBC_DRIVER", "ODBC Driver 17 for SQL Server")

# SQLAlchemy connection URL for the application database
# Can be fully overridden via DATABASE_URL env var (used in Docker)
_DEFAULT_DB_URL = (
    f"mssql+pyodbc://@{SQL_SERVER}/{DATABASE_NAME}"
    f"?driver={ODBC_DRIVER.replace(' ', '+')}"
    f"&Trusted_Connection=yes"
    f"&TrustServerCertificate=yes"
)
DATABASE_URL = os.getenv("DATABASE_URL", _DEFAULT_DB_URL)

# Master DB URL (used only for initial database creation)
_DEFAULT_MASTER_URL = (
    f"mssql+pyodbc://@{SQL_SERVER}/master"
    f"?driver={ODBC_DRIVER.replace(' ', '+')}"
    f"&Trusted_Connection=yes"
    f"&TrustServerCertificate=yes"
)
MASTER_DATABASE_URL = os.getenv("MASTER_DATABASE_URL", _DEFAULT_MASTER_URL)

# ── YOLO Models ────────────────────────────────────────────────────────────
# Vehicle detection — pretrained on COCO (car, truck, bus, motorcycle)
# VEHICLE_MODEL = "yolov8n.pt"          # auto-downloaded by ultralytics
_local_vehicle_model = MODEL_DIR / "yolov8n.pt"
VEHICLE_MODEL = str(_local_vehicle_model) if _local_vehicle_model.exists() else "yolov8n.pt"

# License plate detection — pretrained ANPR model
_local_license_plate_model = MODEL_DIR / "license-plate-finetune-v1m.pt"
LICENSE_PLATE_MODEL = str(_local_license_plate_model) if _local_license_plate_model.exists() else "license-plate-finetune-v1m.pt"

_local_secondary_plate_model = MODEL_DIR / "license_plate_detector.pt"
SECONDARY_LICENSE_PLATE_MODEL = str(_local_secondary_plate_model) if _local_secondary_plate_model.exists() else None

# ── Detection Settings ─────────────────────────────────────────────────────
VEHICLE_CLASSES = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}
VEHICLE_CONF_THRESHOLD = 0.40
PLATE_CONF_THRESHOLD   = 0.40

# ── Tracking ───────────────────────────────────────────────────────────────
TRACKER_TYPE = "bytetrack"   # built into ultralytics — no extra weights needed
MAX_DISAPPEARED = 30          # frames before track is dropped

# ── Virtual Line ───────────────────────────────────────────────────────────
# Expressed as fraction of frame height (0.0 = top, 1.0 = bottom)
# Override per video via the UI or environment variable
LINE_POSITION_RATIO = float(os.getenv("LINE_POSITION_RATIO", "0.25"))
LINE_COLOR          = (0, 255, 255)   # BGR yellow
LINE_THICKNESS      = 2

# ── OCR ────────────────────────────────────────────────────────────────────
OCR_LANGUAGES      = ["en"]
OCR_GPU            = False            # set True if CUDA available
OCR_MIN_CONFIDENCE = 0.3
# Characters to keep after OCR cleanup
PLATE_ALLOWED_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")

# ── Video Processing ───────────────────────────────────────────────────────
FRAME_SKIP          = 2    # process every Nth frame (1 = every frame)
DISPLAY_WIDTH       = 960
DISPLAY_HEIGHT      = 540
SAVE_OUTPUT_VIDEO   = True
OUTPUT_VIDEO_FPS    = 15

# ── Dashboard ──────────────────────────────────────────────────────────────
DASHBOARD_REFRESH_SEC = 3
MAX_LOG_ROWS          = 500
