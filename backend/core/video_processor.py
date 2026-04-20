# core/video_processor.py
# Main pipeline orchestrator
# Wires together: frame extraction -> detection -> tracking ->
#                 line crossing -> plate detection -> OCR -> database

from __future__ import annotations
import cv2
import numpy as np
import time
from pathlib import Path
from loguru import logger
from collections import defaultdict

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import (
    LINE_POSITION_RATIO, LINE_COLOR, LINE_THICKNESS,
    FRAME_SKIP, DISPLAY_WIDTH, DISPLAY_HEIGHT,
    SAVE_OUTPUT_VIDEO, OUTPUT_VIDEO_FPS, OUTPUT_DIR,
    VEHICLE_CONF_THRESHOLD,
)
from core.detector      import VehicleDetector
from core.line_crossing import LineCrossingDetector
from core.plate_detector import PlateDetector
from core.ocr_engine    import OCREngine
from database.db        import insert_event, init_db, insert_or_update_plate, insert_log


class VideoProcessor:
    """
    Full pipeline for processing a pre-recorded video file.

    Usage:
        processor = VideoProcessor(video_path="data/videos/traffic.mp4")
        for frame, stats in processor.process():
            # frame: annotated BGR frame
            # stats: dict with counts, events, fps, etc.
            display(frame)
    """

    def __init__(
        self,
        video_path: str,
        line_ratio: float = LINE_POSITION_RATIO,
        show_display: bool = False,
    ):
        self.video_path   = str(video_path)
        self.line_ratio   = line_ratio
        self.show_display = show_display

        # ── Initialise database ─────────────────────────────────────────
        init_db()

        # ── Lazy-init heavy models (done once per session) ──────────────
        logger.info("Loading models — this may take a moment on first run...")
        self.detector       = VehicleDetector()
        self.plate_detector = PlateDetector()
        self.ocr            = OCREngine()

        # ── State ───────────────────────────────────────────────────────
        self.vehicle_counts: dict[str, int] = defaultdict(int)
        self.recent_events:  list[dict]     = []
        self.total_crossed   = 0
        self._line_detector: LineCrossingDetector | None = None
        self._writer: cv2.VideoWriter | None = None
        self._running = False

        # ── Plate cache: track_id -> best plate text seen so far ────────
        # This allows continuous plate detection across frames
        # instead of only at crossing time
        # {track_id: {"text": str, "confidence": float, "attempts": int}}
        self._plate_cache: dict[int, dict] = {}
        
        # ── Tracking Buffer for real-time interpolation (smoothing) ─────
        # track_id -> {"bbox": list, "label": str, "last_seen": int, "missing_count": 0}
        self._tracking_buffer: dict[int, dict] = {}
        self._max_missing_frames = 5

    # ── Main entry point ──────────────────────────────────────────────────

    def process(self):
        """
        Generator that yields (annotated_frame, stats_dict) for each
        processed frame.

        stats_dict keys:
            frame_number, fps, total_crossed, vehicle_counts,
            recent_events, line_y, video_name
        """
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {self.video_path}")

        fps_src   = cap.get(cv2.CAP_PROP_FPS) or 25
        width     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height    = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_f   = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        line_y    = int(height * self.line_ratio)

        self._line_detector = LineCrossingDetector(line_y=line_y)
        self._line_detector.reset()
        self.vehicle_counts.clear()
        self.recent_events.clear()
        self._plate_cache.clear()
        self.total_crossed = 0
        self._running      = True

        # Output video writer
        if SAVE_OUTPUT_VIDEO:
            self._writer = self._make_writer(width, height)

        logger.info(
            f"Processing: {Path(self.video_path).name} | "
            f"{width}x{height} @ {fps_src:.1f}fps | {total_f} frames"
        )

        frame_num  = 0
        t_prev     = time.time()

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret:
                    break

                frame_num += 1
                if frame_num % FRAME_SKIP != 0:
                    continue

                # ── Detection + Tracking ────────────────────────────────
                raw_detections = self.detector.detect_with_tracking(frame)
                
                # ── Smoothing layer (Real-time Interpolation) ───────────
                detections = self._smooth_detections(raw_detections, frame_num)

                # ── Continuous plate detection on ALL tracked vehicles ──
                # Run plate detection on every vehicle, cache best result
                self._detect_plates_continuous(frame, detections)

                # ── Line crossing ───────────────────────────────────────
                events = self._line_detector.update(detections)

                for event in events:
                    self.total_crossed           += 1
                    self.vehicle_counts[event["label"]] += 1

                    # Get plate text: try cache first, then run pipeline
                    track_id = event.get("track_id")
                    plate_text = self._get_best_plate(track_id, frame, event["bbox"])

                    self._save_event(event, plate_text)
                    event["plate"] = plate_text
                    self.recent_events.insert(0, event)
                    if len(self.recent_events) > 50:
                        self.recent_events.pop()

                # ── Annotate frame ──────────────────────────────────────
                annotated = self._annotate(frame, detections, line_y)

                if self._writer:
                    self._writer.write(annotated)

                # ── FPS calculation ─────────────────────────────────────
                t_now = time.time()
                fps   = 1.0 / max(t_now - t_prev, 1e-6)
                t_prev = t_now

                stats = {
                    "frame_number":   frame_num,
                    "total_frames":   total_f,
                    "fps":            round(fps, 1),
                    "total_crossed":  self.total_crossed,
                    "vehicle_counts": dict(self.vehicle_counts),
                    "recent_events":  list(self.recent_events),
                    "line_y":         line_y,
                    "video_name":     Path(self.video_path).name,
                }

                yield annotated, stats

        finally:
            cap.release()
            if self._writer:
                self._writer.release()
            self._running = False
            logger.info("Video processing complete.")

    def stop(self):
        self._running = False

    def _smooth_detections(self, detections: list[dict], frame_num: int) -> list[dict]:
        """
        Handle real-time smoothing. If a track ID is missing for a few frames,
        we 'persist' its last known position to avoid flickering.
        """
        current_ids = {d["track_id"] for d in detections if "track_id" in d}
        
        # Update buffer with current detections
        for det in detections:
            track_id = det.get("track_id")
            if track_id is not None:
                self._tracking_buffer[track_id] = {
                    "bbox": det["bbox"],
                    "label": det["label"],
                    "confidence": det.get("confidence", 0),
                    "last_seen": frame_num,
                    "missing_count": 0
                }

        # Find missing tracks that were seen recently
        smoothed = list(detections)
        to_remove = []
        
        for tid, data in self._tracking_buffer.items():
            if tid not in current_ids:
                if data["missing_count"] < self._max_missing_frames:
                    data["missing_count"] += 1
                    # Add back the missing detection (persisted)
                    smoothed.append({
                        "bbox": data["bbox"],
                        "label": data["label"],
                        "confidence": data["confidence"],
                        "track_id": tid,
                        "interpolated": True
                    })
                else:
                    to_remove.append(tid)

        for tid in to_remove:
            del self._tracking_buffer[tid]
            
        return smoothed

    # ── Plate detection helpers ──────────────────────────────────────────

    def _detect_plates_continuous(self, frame: np.ndarray, detections: list[dict]):
        """
        Run plate detection on each tracked vehicle and cache the best result.
        This runs on EVERY frame so we get plates while vehicles are large
        and clearly visible, not just at crossing time.
        """
        for det in detections:
            track_id = det.get("track_id")
            if track_id is None:
                continue

            cache = self._plate_cache.get(track_id, {"text": "UNKNOWN", "confidence": 0.0, "attempts": 0})

            # Skip if we already have a high-confidence plate for this track
            if cache["confidence"] >= 0.7 and cache["text"] != "UNKNOWN":
                self._plate_cache[track_id] = cache
                continue

            # Limit attempts to avoid excessive processing
            # Cars need more attempts since their plates are smaller
            if cache["attempts"] >= 15:
                self._plate_cache[track_id] = cache
                continue

            cache["attempts"] += 1

            try:
                plate_text, plate_conf = self._run_plate_pipeline_with_conf(frame, det["bbox"])
                if plate_text != "UNKNOWN" and plate_conf > cache["confidence"]:
                    cache["text"] = plate_text
                    cache["confidence"] = plate_conf
                    logger.info(
                        f"PLATE DETECTED | track={track_id} plate={plate_text} "
                        f"conf={plate_conf:.2f} (attempt {cache['attempts']})"
                    )
            except Exception as e:
                logger.debug(f"Plate detection error for track {track_id}: {e}")

            self._plate_cache[track_id] = cache

    def _get_best_plate(self, track_id: int, frame: np.ndarray, bbox: list[int]) -> str:
        """Get the best plate text for a track, with one final attempt if needed."""
        cached = self._plate_cache.get(track_id, {})
        cached_text = cached.get("text", "UNKNOWN")

        if cached_text != "UNKNOWN":
            return cached_text

        # One final attempt at crossing time
        plate_text = self._run_plate_pipeline(frame, bbox)
        return plate_text

    def _run_plate_pipeline_with_conf(
        self, frame: np.ndarray, vehicle_bbox: list[int]
    ) -> tuple[str, float]:
        """Detect plate within vehicle bbox, run OCR, return (text, confidence)."""
        try:
            plates = self.plate_detector.detect_in_vehicle_bbox(frame, vehicle_bbox)
            if not plates:
                return "UNKNOWN", 0.0

            # Use highest-confidence plate
            best = max(plates, key=lambda p: p["confidence"])
            text = self.ocr.read_plate(best["crop"])
            return text, best["confidence"]
        except Exception as e:
            logger.debug(f"Plate pipeline error: {e}")
            return "UNKNOWN", 0.0

    def _run_plate_pipeline(self, frame: np.ndarray, vehicle_bbox: list[int]) -> str:
        """Detect plate within vehicle bbox then run OCR."""
        try:
            plates = self.plate_detector.detect_in_vehicle_bbox(frame, vehicle_bbox)
            if not plates:
                # Fallback: try full-frame detection near the vehicle
                full_plates = self.plate_detector.detect_on_full_frame(frame)
                # Filter to plates near the vehicle bbox
                vx1, vy1, vx2, vy2 = vehicle_bbox
                vcx, vcy = (vx1 + vx2) // 2, (vy1 + vy2) // 2
                nearby = []
                for p in full_plates:
                    px1, py1, px2, py2 = p["bbox"]
                    pcx, pcy = (px1 + px2) // 2, (py1 + py2) // 2
                    # Check if plate center is near/inside vehicle bbox
                    if (vx1 - 50 <= pcx <= vx2 + 50) and (vy1 - 50 <= pcy <= vy2 + 50):
                        nearby.append(p)
                if nearby:
                    best = max(nearby, key=lambda p: p["confidence"])
                    return self.ocr.read_plate(best["crop"])

                # If no plates are found after full frame correlation, return UNKNOWN
                # Do NOT run OCR on the whole vehicle crop as it creates false positives
                # from watermarks, badges, and headlights.
                return "UNKNOWN"

            # Use highest-confidence plate
            best = max(plates, key=lambda p: p["confidence"])
            return self.ocr.read_plate(best["crop"])
        except Exception as e:
            logger.warning(f"Plate pipeline error: {e}")
            return "UNKNOWN"

    def _save_event(self, event: dict, plate_text: str):
        try:
            insert_event(
                vehicle_type=event["label"],
                plate_number=plate_text,
                track_id=event.get("track_id"),
                confidence=event.get("confidence"),
                video_source=Path(self.video_path).name,
            )
            # Also save to dedicated license_plates table
            if plate_text and plate_text != "UNKNOWN":
                insert_or_update_plate(
                    plate_number=plate_text,
                    vehicle_type=event["label"],
                    video_source=Path(self.video_path).name,
                )
        except Exception as e:
            logger.error(f"DB insert failed: {e}")
            try:
                insert_log("ERROR", f"DB insert failed: {e}", "video_processor")
            except Exception:
                pass

    def _annotate(
        self,
        frame: np.ndarray,
        detections: list[dict],
        line_y: int,
    ) -> np.ndarray:
        out = frame.copy()

        # Draw virtual line
        h, w = out.shape[:2]
        cv2.line(out, (0, line_y), (w, line_y), LINE_COLOR, LINE_THICKNESS)
        cv2.putText(out, "COUNTING LINE", (10, line_y - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, LINE_COLOR, 1)

        # Draw vehicle bboxes + labels + plate text
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            label    = det["label"]
            track_id = det.get("track_id", "?")
            conf     = det.get("confidence", 0)
            color    = self._class_color(label)

            cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
            text = f"{label} #{track_id} {conf:.0%}"
            cv2.putText(out, text, (x1, y1 - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

            # Show plate text if available from cache
            if isinstance(track_id, int) and track_id in self._plate_cache:
                plate_info = self._plate_cache[track_id]
                plate_text = plate_info.get("text", "")
                if plate_text and plate_text != "UNKNOWN":
                    # Draw plate text below the vehicle box
                    cv2.putText(out, f"PLATE: {plate_text}",
                                (x1, y2 + 16),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        # HUD — counts
        y_hud = 30
        cv2.rectangle(out, (0, 0), (220, 30 + 22 * (len(self.vehicle_counts) + 1)), (0, 0, 0), -1)
        cv2.putText(out, f"Total crossed: {self.total_crossed}",
                    (8, y_hud), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        for label, cnt in self.vehicle_counts.items():
            y_hud += 22
            cv2.putText(out, f"  {label}: {cnt}",
                        (8, y_hud), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        self._class_color(label), 1)

        return out

    @staticmethod
    def _class_color(label: str) -> tuple[int, int, int]:
        colors = {
            "car":        (0, 200, 0),
            "truck":      (0, 100, 255),
            "bus":        (255, 100, 0),
            "motorcycle": (200, 0, 200),
        }
        return colors.get(label, (200, 200, 200))

    def _make_writer(self, width: int, height: int) -> cv2.VideoWriter:
        out_path = str(OUTPUT_DIR / f"output_{Path(self.video_path).stem}.mp4")
        fourcc   = cv2.VideoWriter_fourcc(*"mp4v")
        writer   = cv2.VideoWriter(out_path, fourcc, OUTPUT_VIDEO_FPS, (width, height))
        logger.info(f"Saving annotated video to: {out_path}")
        return writer
