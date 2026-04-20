# api/main.py
# FastAPI service — REST + WebSocket endpoints for React frontend
#
# Run with:  uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import asyncio
import base64
import cv2
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import (
    init_db, get_all_events, get_counts_by_type, insert_event,
    get_logs, insert_log,
    get_all_plates, search_plates,
    clear_all_events, clear_logs, clear_plates,
)
from config.settings import VIDEO_DIR, LINE_POSITION_RATIO

app = FastAPI(
    title="Smart City Traffic API",
    description="AI-powered vehicle tracking and license plate recognition",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


# ══════════════════════════════════════════════════════════════════════════
# Video processing state (singleton)
# ══════════════════════════════════════════════════════════════════════════

class VideoState:
    """Thread-safe state for the video processing pipeline."""
    def __init__(self):
        self.processing = False
        self.stop_requested = False
        self.current_frame = None          # latest annotated BGR frame
        self.stats = {}
        self.video_name = ""
        self.processor = None
        self._thread = None
        self._lock = threading.Lock()
        self._ws_clients: list[WebSocket] = []

    def start(self, video_path: str, line_ratio: float):
        if self.processing:
            return False
        self.stop_requested = False
        self.processing = True
        self.video_name = Path(video_path).name
        self.stats = {}
        self.current_frame = None

        self._thread = threading.Thread(
            target=self._run, args=(video_path, line_ratio), daemon=True
        )
        self._thread.start()
        insert_log("INFO", f"Started processing: {self.video_name}", "api")
        return True

    def stop(self):
        self.stop_requested = True
        if self.processor:
            self.processor.stop()
        insert_log("INFO", "Processing stopped by user", "api")

    def _run(self, video_path: str, line_ratio: float):
        from core.video_processor import VideoProcessor
        try:
            self.processor = VideoProcessor(video_path=video_path, line_ratio=line_ratio)
            for frame, stats in self.processor.process():
                if self.stop_requested:
                    break
                with self._lock:
                    self.current_frame = frame
                    self.stats = stats
        except Exception as e:
            insert_log("ERROR", f"Processing error: {e}", "api")
        finally:
            self.processing = False
            self.processor = None
            insert_log("INFO", "Processing completed", "api")

    def get_frame_base64(self, quality: int = 70) -> Optional[str]:
        with self._lock:
            if self.current_frame is None:
                return None
            _, buf = cv2.imencode(".jpg", self.current_frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            return base64.b64encode(buf).decode("utf-8")

    def get_stats(self) -> dict:
        with self._lock:
            return dict(self.stats) if self.stats else {}


video_state = VideoState()


# ══════════════════════════════════════════════════════════════════════════
# Schemas
# ══════════════════════════════════════════════════════════════════════════

class EventCreate(BaseModel):
    vehicle_type: str
    plate_number: Optional[str] = "UNKNOWN"
    track_id:     Optional[int] = None
    confidence:   Optional[float] = None
    video_source: Optional[str] = None

class VideoStartRequest(BaseModel):
    video_name: str
    line_ratio: Optional[float] = None


# ══════════════════════════════════════════════════════════════════════════
# Routes — Health
# ══════════════════════════════════════════════════════════════════════════

@app.get("/", tags=["health"])
def root():
    return {"status": "ok", "service": "Smart City Traffic API v2.0"}

@app.get("/health", tags=["health"])
def health():
    return {"status": "healthy"}


# ══════════════════════════════════════════════════════════════════════════
# Routes — Video Control
# ══════════════════════════════════════════════════════════════════════════

@app.get("/videos", tags=["video"])
def list_videos():
    """List available video files in data/videos/."""
    files = sorted(VIDEO_DIR.glob("*.mp4")) + sorted(VIDEO_DIR.glob("*.avi"))
    return [{"name": f.name, "size_mb": round(f.stat().st_size / 1_048_576, 1)} for f in files]


@app.post("/video/start", tags=["video"])
def start_video(req: VideoStartRequest):
    """Start processing a video file."""
    video_path = VIDEO_DIR / req.video_name
    if not video_path.exists():
        raise HTTPException(status_code=404, detail=f"Video not found: {req.video_name}")
    if video_state.processing:
        raise HTTPException(status_code=409, detail="Already processing a video. Stop it first.")

    line_ratio = req.line_ratio if req.line_ratio is not None else LINE_POSITION_RATIO
    video_state.start(str(video_path), line_ratio)
    return {"status": "started", "video": req.video_name, "line_ratio": line_ratio}


@app.post("/video/stop", tags=["video"])
def stop_video():
    """Stop the current video processing."""
    if not video_state.processing:
        return {"status": "not_running"}
    video_state.stop()
    return {"status": "stopping"}


@app.get("/video/status", tags=["video"])
def video_status():
    """Get current video processing status."""
    stats = video_state.get_stats()
    return {
        "processing": video_state.processing,
        "video_name": video_state.video_name,
        "frame_number": stats.get("frame_number", 0),
        "total_frames": stats.get("total_frames", 0),
        "fps": stats.get("fps", 0),
        "total_crossed": stats.get("total_crossed", 0),
        "vehicle_counts": stats.get("vehicle_counts", {}),
        "recent_events": stats.get("recent_events", [])[:10],
    }


@app.get("/video/frame", tags=["video"])
def get_frame(quality: int = Query(70, ge=10, le=100)):
    """Get the latest processed frame as base64 JPEG."""
    b64 = video_state.get_frame_base64(quality)
    if b64 is None:
        raise HTTPException(status_code=204, detail="No frame available")
    return {"frame": b64}


# ══════════════════════════════════════════════════════════════════════════
# WebSocket — Live Video Stream
# ══════════════════════════════════════════════════════════════════════════

@app.websocket("/ws/video")
async def ws_video(websocket: WebSocket):
    """
    Stream live annotated video frames over WebSocket.
    Sends JSON: {"frame": "<base64 jpeg>", "stats": {...}}
    """
    await websocket.accept()
    try:
        while True:
            if video_state.processing:
                # Use to_thread to prevent blocking the async event loop with cv2.imencode
                b64 = await asyncio.to_thread(video_state.get_frame_base64, 65)
                stats = await asyncio.to_thread(video_state.get_stats)
                
                if b64:
                    await websocket.send_json({
                        "frame": b64,
                        "stats": {
                            "frame_number": stats.get("frame_number", 0),
                            "total_frames": stats.get("total_frames", 0),
                            "fps": stats.get("fps", 0),
                            "total_crossed": stats.get("total_crossed", 0),
                            "vehicle_counts": stats.get("vehicle_counts", {}),
                            "recent_events": stats.get("recent_events", [])[:8],
                        }
                    })
            await asyncio.sleep(0.05)  # ~20 FPS check
    except (WebSocketDisconnect, RuntimeError):
        pass # Client disconnected normally or connection dropped
    except Exception as e:
        logger.debug(f"Websocket error: {e}")



# ══════════════════════════════════════════════════════════════════════════
# Routes — Events
# ══════════════════════════════════════════════════════════════════════════

@app.get("/events", tags=["events"])
def list_events(limit: int = Query(100, le=500)):
    """Return recent vehicle crossing events."""
    return get_all_events(limit=limit)

@app.post("/events", tags=["events"])
def create_event(payload: EventCreate):
    """Manually insert a vehicle event (for testing)."""
    event = insert_event(
        vehicle_type=payload.vehicle_type,
        plate_number=payload.plate_number or "UNKNOWN",
        track_id=payload.track_id,
        confidence=payload.confidence,
        video_source=payload.video_source,
    )
    return {"status": "created", "id": event.id}


# ══════════════════════════════════════════════════════════════════════════
# Routes — Analytics
# ══════════════════════════════════════════════════════════════════════════

@app.get("/analytics/counts", tags=["analytics"])
def counts_by_type():
    """Aggregate vehicle counts grouped by type."""
    return get_counts_by_type()

@app.get("/analytics/summary", tags=["analytics"])
def summary():
    """High-level dashboard summary."""
    counts = get_counts_by_type()
    return {
        "total_crossings": sum(counts.values()),
        "by_type":         counts,
    }


# ══════════════════════════════════════════════════════════════════════════
# Routes — Logs
# ══════════════════════════════════════════════════════════════════════════

@app.get("/logs", tags=["logs"])
def list_logs(limit: int = Query(100, le=500), level: Optional[str] = None):
    """Return application log entries."""
    return get_logs(limit=limit, level=level)


# ══════════════════════════════════════════════════════════════════════════
# Routes — License Plates
# ══════════════════════════════════════════════════════════════════════════

@app.get("/plates", tags=["plates"])
def list_plates(limit: int = Query(100, le=500)):
    """Return all detected license plates (deduplicated)."""
    return get_all_plates(limit=limit)

@app.get("/plates/search", tags=["plates"])
def plate_search(q: str = Query(..., description="Plate number to search for")):
    """Search license plates by partial plate number."""
    return search_plates(q)


# ══════════════════════════════════════════════════════════════════════════
# Routes — Database Management
# ══════════════════════════════════════════════════════════════════════════

@app.post("/database/clear", tags=["database"])
def clear_database():
    """Clear all tables (events, logs, plates)."""
    clear_all_events()
    clear_logs()
    clear_plates()
    insert_log("INFO", "Database cleared via API", "api")
    return {"status": "cleared"}


# ══════════════════════════════════════════════════════════════════════════
# Serve React build (production)
# ══════════════════════════════════════════════════════════════════════════

_frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")


# ── Run directly ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
