# utils/drawing.py
# Shared OpenCV drawing utilities

import cv2
import numpy as np
from typing import Tuple


COLORS = {
    "car":        (0,   200,   0),
    "truck":      (0,   100, 255),
    "bus":        (255, 100,   0),
    "motorcycle": (200,   0, 200),
    "default":    (200, 200, 200),
}


def draw_bbox(
    frame: np.ndarray,
    bbox: list[int],
    label: str,
    track_id: int = None,
    conf: float = None,
    color: Tuple[int, int, int] = None,
) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    c = color or COLORS.get(label, COLORS["default"])
    cv2.rectangle(frame, (x1, y1), (x2, y2), c, 2)

    parts = [label]
    if track_id is not None:
        parts.append(f"#{track_id}")
    if conf is not None:
        parts.append(f"{conf:.0%}")

    text = " ".join(parts)
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), c, -1)
    cv2.putText(frame, text, (x1 + 2, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return frame


def draw_virtual_line(
    frame: np.ndarray,
    line_y: int,
    color=(0, 255, 255),
    thickness=2,
    label="COUNTING LINE",
) -> np.ndarray:
    h, w = frame.shape[:2]
    cv2.line(frame, (0, line_y), (w, line_y), color, thickness)
    cv2.putText(frame, label, (10, line_y - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1)
    return frame


def draw_hud(
    frame: np.ndarray,
    counts: dict,
    total: int,
    fps: float = None,
) -> np.ndarray:
    lines = [f"Total: {total}"]
    if fps:
        lines.append(f"FPS: {fps:.1f}")
    for label, cnt in counts.items():
        lines.append(f"  {label}: {cnt}")

    pad     = 6
    lh      = 22
    box_h   = pad * 2 + lh * len(lines)
    box_w   = 200

    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (box_w, box_h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.5, frame, 0.5, 0, frame)

    y = pad + lh - 6
    for i, line in enumerate(lines):
        color = (255, 255, 255) if i < 2 else COLORS.get(line.strip().split(":")[0], (200, 200, 200))
        cv2.putText(frame, line, (8, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1)
        y += lh

    return frame
