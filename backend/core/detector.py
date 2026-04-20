# core/detector.py
# YOLOv8 vehicle detection — pretrained on COCO dataset
# Detects: car (2), motorcycle (3), bus (5), truck (7)

from __future__ import annotations
import numpy as np
from ultralytics import YOLO
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import (
    VEHICLE_MODEL, VEHICLE_CLASSES, VEHICLE_CONF_THRESHOLD
)


class VehicleDetector:
    """
    Wraps YOLOv8 (COCO pretrained) and filters results to vehicle classes only.
    """

    def __init__(self, model_path: str = VEHICLE_MODEL, conf: float = VEHICLE_CONF_THRESHOLD):
        logger.info(f"Loading vehicle detection model: {model_path}")
        self.model = YOLO(model_path)
        self.conf  = conf
        self.class_map = VEHICLE_CLASSES   # {coco_id: label_str}
        logger.success("Vehicle detector ready.")

    def detect(self, frame: np.ndarray) -> list[dict]:
        """
        Run inference on a single BGR frame.

        Returns a list of detections, each:
        {
            "bbox":       [x1, y1, x2, y2],   # absolute pixels
            "confidence": float,
            "class_id":   int,
            "label":      str,                 # "car" / "truck" / "bus" / "motorcycle"
        }
        """
        results = self.model(
            frame,
            conf=self.conf,
            classes=list(self.class_map.keys()),
            verbose=False,
        )[0]

        detections = []
        for box in results.boxes:
            cls_id = int(box.cls[0])
            if cls_id not in self.class_map:
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            detections.append({
                "bbox":       [x1, y1, x2, y2],
                "confidence": float(box.conf[0]),
                "class_id":   cls_id,
                "label":      self.class_map[cls_id],
            })

        return detections

    def detect_with_tracking(self, frame: np.ndarray) -> list[dict]:
        """
        Run YOLOv8 + ByteTrack in one call (ultralytics built-in tracker).

        Returns a list of tracked detections, each with an additional:
            "track_id": int
        """
        results = self.model.track(
            frame,
            conf=self.conf,
            classes=list(self.class_map.keys()),
            tracker="bytetrack.yaml",
            persist=True,
            verbose=False,
        )[0]

        detections = []
        if results.boxes.id is None:
            return detections   # no tracks yet

        for box, track_id in zip(results.boxes, results.boxes.id.int().tolist()):
            cls_id = int(box.cls[0])
            if cls_id not in self.class_map:
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            detections.append({
                "bbox":       [x1, y1, x2, y2],
                "confidence": float(box.conf[0]),
                "class_id":   cls_id,
                "label":      self.class_map[cls_id],
                "track_id":   track_id,
            })

        return detections
