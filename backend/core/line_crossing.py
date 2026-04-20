# core/line_crossing.py
# Virtual line crossing detector
# Tracks centroid positions frame-to-frame and fires an event
# when a vehicle centroid transitions from one side of the line to the other.

from __future__ import annotations
import numpy as np
from loguru import logger


class LineCrossingDetector:
    """
    Maintains per-track centroid history and detects line crossing events.

    The virtual line is horizontal, positioned at y = line_y (pixels).
    A crossing is detected when a track's centroid moves from above the line
    (y < line_y) to below it (y > line_y) — i.e. top-to-bottom travel.
    Both directions are detected; direction is reported in the event.
    """

    def __init__(self, line_y: int, min_frames: int = 2):
        """
        Args:
            line_y:     Pixel y-coordinate of the virtual line.
            min_frames: Minimum frames a track must exist before crossing
                        is considered (avoids false positives on first detection).
        """
        self.line_y    = line_y
        self.min_frames = min_frames

        # track_id → {"positions": [y, ...], "crossed": bool}
        self._tracks: dict[int, dict] = {}

    # ── Public API ────────────────────────────────────────────────────────

    def update(self, detections: list[dict]) -> list[dict]:
        """
        Feed current-frame detections (must include 'track_id' and 'bbox').
        Returns list of crossing events that happened this frame.

        Event dict:
        {
            "track_id":     int,
            "label":        str,
            "direction":    "down" | "up",
            "bbox":         [x1,y1,x2,y2],
            "confidence":   float,
        }
        """
        seen_ids: set[int] = set()
        events: list[dict] = []

        for det in detections:
            tid = det.get("track_id")
            if tid is None:
                continue

            seen_ids.add(tid)
            cx, cy = self._centroid(det["bbox"])

            if tid not in self._tracks:
                self._tracks[tid] = {"positions": [], "crossed": False}

            state = self._tracks[tid]
            state["positions"].append(cy)

            # Need at least 2 positions to detect direction
            if len(state["positions"]) < self.min_frames:
                continue

            # Already crossed — don't fire twice for the same vehicle
            if state["crossed"]:
                continue

            prev_y = state["positions"][-2]
            curr_y = state["positions"][-1]

            crossed, direction = self._check_crossing(prev_y, curr_y)
            if crossed:
                state["crossed"] = True
                events.append({
                    "track_id":   tid,
                    "label":      det.get("label", "unknown"),
                    "direction":  direction,
                    "bbox":       det["bbox"],
                    "confidence": det.get("confidence", 0.0),
                })
                logger.info(
                    f"LINE CROSSED | track={tid} type={det.get('label')} dir={direction}"
                )

        # Clean up stale tracks (not seen this frame) to free memory
        stale = set(self._tracks.keys()) - seen_ids
        for tid in stale:
            del self._tracks[tid]

        return events

    def reset(self):
        """Clear all track state (call when loading a new video)."""
        self._tracks.clear()

    # ── Internals ─────────────────────────────────────────────────────────

    def _centroid(self, bbox: list[int]) -> tuple[int, int]:
        x1, y1, x2, y2 = bbox
        return (x1 + x2) // 2, (y1 + y2) // 2

    def _check_crossing(
        self, prev_y: int, curr_y: int
    ) -> tuple[bool, str]:
        """
        Returns (crossed: bool, direction: str).
        direction is "down" (top→bottom) or "up" (bottom→top).
        """
        if prev_y < self.line_y <= curr_y:
            return True, "down"
        if prev_y > self.line_y >= curr_y:
            return True, "up"
        return False, ""

    # ── Drawing helper ────────────────────────────────────────────────────

    def draw_line(self, frame: np.ndarray, color=(0, 255, 255), thickness=2) -> np.ndarray:
        import cv2
        h, w = frame.shape[:2]
        cv2.line(frame, (0, self.line_y), (w, self.line_y), color, thickness)
        cv2.putText(
            frame, "COUNTING LINE",
            (10, self.line_y - 8),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1
        )
        return frame