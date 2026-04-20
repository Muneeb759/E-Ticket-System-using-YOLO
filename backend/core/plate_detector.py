# core/plate_detector.py
# YOLO-based license plate detector (ANPR)
# Uses the license_plate_detector.pt model from models/ folder

from __future__ import annotations
import numpy as np
import cv2
from pathlib import Path
from ultralytics import YOLO
from loguru import logger
import torch
try:
    from transformers import AutoImageProcessor, AutoModelForObjectDetection
except ImportError:
    AutoImageProcessor = None
    AutoModelForObjectDetection = None

from config.settings import LICENSE_PLATE_MODEL, SECONDARY_LICENSE_PLATE_MODEL, PLATE_CONF_THRESHOLD


def calculate_iou(box1: list[int], box2: list[int]) -> float:
    """Calculate Intersection over Union of two bounding boxes."""
    x1, y1, x2, y2 = box1
    x3, y3, x4, y4 = box2

    x_inter1 = max(x1, x3)
    y_inter1 = max(y1, y3)
    x_inter2 = min(x2, x4)
    y_inter2 = min(y2, y4)

    width_inter = max(0, x_inter2 - x_inter1)
    height_inter = max(0, y_inter2 - y_inter1)

    area_inter = width_inter * height_inter
    area_box1 = (x2 - x1) * (y2 - y1)
    area_box2 = (x4 - x3) * (y4 - y3)

    area_union = area_box1 + area_box2 - area_inter
    if area_union == 0:
        return 0.0
    return area_inter / area_union


def _ensure_model(model_path: str) -> str:
    """
    Checks if model exists locally.
    If it's the license-plate-finetune-v1m.pt and missing, it will attempt download.
    """
    p = Path(model_path).resolve()

    if not p.exists():
        if p.name == "license-plate-finetune-v1m.pt":
            logger.info(f"Model {p.name} not found locally. Attempting auto-download from Hugging Face...")
            try:
                from huggingface_hub import hf_hub_download
                from config.settings import MODEL_DIR
                hf_hub_download(
                    repo_id="morsetechlab/yolov11-license-plate-detection",
                    filename="license-plate-finetune-v1m.pt",
                    local_dir=MODEL_DIR
                )
                if p.exists():
                    logger.success(f"Successfully downloaded {p.name}")
                    return str(p)
            except Exception as e:
                logger.error(f"Auto-download failed: {e}")

        raise RuntimeError(
            "\n[ERROR] License plate model NOT FOUND\n"
            f"Place your file here:\n{p}\n\n"
            "Example file name:\nlicense-plate-finetune-v1m.pt\n"
        )

    if p.stat().st_size < 10_000:
        raise RuntimeError(
            f"[ERROR] Model file is corrupted or incomplete:\n{p}"
        )

    return str(p)


class PlateDetector:
    """
    YOLO-based license plate detector (ANPR).
    Detects license plates in frames or vehicle crops.
    """

    def __init__(
        self,
        model_path: str = str(LICENSE_PLATE_MODEL),
        secondary_model_path: str = str(SECONDARY_LICENSE_PLATE_MODEL),
        conf: float = None,
    ):
        model_path = _ensure_model(model_path)

        # YOLOv11 license plate model is much more accurate.
        # 0.25-0.35 is usually a good range.
        self.conf = conf if conf is not None else 0.35

        logger.info(f"Loading primary license plate model: {model_path}")
        self.model = YOLO(model_path)

        # Initialize secondary model if available
        self.secondary_model = None
        if secondary_model_path and Path(secondary_model_path).exists():
            logger.info(f"Loading secondary license plate model: {secondary_model_path}")
            self.secondary_model = YOLO(secondary_model_path)
            self.secondary_conf = 0.30  # Adjust as needed for the secondary model
        else:
            logger.warning(f"Secondary license plate model not found at {secondary_model_path}")

        # Fallback 1: OpenCV Haar Cascade
        haar_path = cv2.data.haarcascades + "haarcascade_russian_plate_number.xml"
        self.haar_cascade = cv2.CascadeClassifier(haar_path)
        logger.info(f"Loaded Haar Cascade fallback from: {haar_path}")
        
        # Fallback 2: Hugging Face YOLOS (nickmuchi/yolos-small-finetuned-license-plate-detection)
        self.yolos_available = False
        if AutoImageProcessor and AutoModelForObjectDetection:
            try:
                logger.info("Initialising Hugging Face YOLOS detector (nickmuchi/yolos-small-finetuned-license-plate-detection)...")
                self.yolos_processor = AutoImageProcessor.from_pretrained("nickmuchi/yolos-small-finetuned-license-plate-detection")
                self.yolos_model = AutoModelForObjectDetection.from_pretrained("nickmuchi/yolos-small-finetuned-license-plate-detection")
                self.yolos_model.eval()
                if torch.cuda.is_available():
                    self.yolos_model.to('cuda')
                self.yolos_available = True
                logger.success("YOLOS detector loaded successfully into ensemble.")
            except Exception as e:
                logger.warning(f"Failed to load Hugging Face YOLOS model: {e}")
        else:
            logger.debug("Hugging Face YOLOS detector skipped (transformers not installed).")

        logger.success("License plate detector ready.")

    def detect(self, frame: np.ndarray) -> list[dict]:
        """
        Detect license plates in a frame using multiple models.
        Returns merged list of dicts with bbox, confidence, and crop.
        """
        all_plates = []

        # 1. Primary Model
        results = self.model(frame, conf=self.conf, verbose=False)[0]
        for box in results.boxes:
            all_plates.append({
                "bbox": list(map(int, box.xyxy[0].tolist())),
                "confidence": float(box.conf[0]),
                "source": "primary"
            })

        # 2. Secondary Model
        if self.secondary_model:
            results2 = self.secondary_model(frame, conf=self.secondary_conf, verbose=False)[0]
            for box in results2.boxes:
                all_plates.append({
                    "bbox": list(map(int, box.xyxy[0].tolist())),
                    "confidence": float(box.conf[0]),
                    "source": "secondary"
                })

        if not all_plates:
            return []

        # 3. Merge detections based on IoU and confidence
        # Sort by confidence descending
        all_plates.sort(key=lambda x: x["confidence"], reverse=True)
        
        merged_plates = []
        for plate in all_plates:
            keep = True
            for existing in merged_plates:
                iou = calculate_iou(plate["bbox"], existing["bbox"])
                if iou > 0.45: # Significant overlap
                    keep = False
                    break
            
            if keep:
                # Add crop and formatting
                x1, y1, x2, y2 = plate["bbox"]
                
                # Expand bbox slightly for better OCR
                h, w = frame.shape[:2]
                pad_x = max(3, int((x2 - x1) * 0.05))
                pad_y = max(3, int((y2 - y1) * 0.10))
                ex1 = max(0, x1 - pad_x)
                ey1 = max(0, y1 - pad_y)
                ex2 = min(w, x2 + pad_x)
                ey2 = min(h, y2 + pad_y)

                crop = frame[ey1:ey2, ex1:ex2]
                if crop.size > 0:
                    plate["crop"] = crop
                    plate["bbox"] = [ex1, ey1, ex2, ey2] # Update to expanded bbox
                    merged_plates.append(plate)

        return merged_plates

    def detect_in_vehicle_bbox(
        self, frame: np.ndarray, vehicle_bbox: list[int]
    ) -> list[dict]:
        """
        Detect plates within a vehicle bounding box region.
        Uses the vehicle crop for detection, then maps back to full-frame coords.
        Includes multi-strategy approach for small vehicles (cars).
        """
        x1, y1, x2, y2 = vehicle_bbox

        # Add padding around vehicle bbox for better plate detection
        h, w = frame.shape[:2]
        pad_x = int((x2 - x1) * 0.08)
        pad_y = int((y2 - y1) * 0.08)
        vx1 = max(0, x1 - pad_x)
        vy1 = max(0, y1 - pad_y)
        vx2 = min(w, x2 + pad_x)
        vy2 = min(h, y2 + pad_y)

        vehicle_crop = frame[vy1:vy2, vx1:vx2]
        if vehicle_crop.size == 0:
            return []

        # Upscale crops for better plate detection
        # Cars are typically 150-400px in surveillance footage;
        # their plates are very small and need aggressive upscaling
        crop_h, crop_w = vehicle_crop.shape[:2]
        if crop_h < 400 or crop_w < 400:
            scale = max(400 / max(crop_h, 1), 400 / max(crop_w, 1), 1.5)
            scale = min(scale, 5.0)  # cap at 5x
            vehicle_crop_upscaled = cv2.resize(
                vehicle_crop,
                (int(crop_w * scale), int(crop_h * scale)),
                interpolation=cv2.INTER_CUBIC
            )
        else:
            vehicle_crop_upscaled = vehicle_crop

        plates = self.detect(vehicle_crop_upscaled)

        # Strategy 2: If no plates found, try the lower half of the vehicle
        # (car plates are typically on the bumper — bottom 40% of vehicle)
        if not plates:
            lower_h = int(crop_h * 0.55)  # bottom 55%
            lower_crop = vehicle_crop[crop_h - lower_h:, :]
            if lower_crop.size > 0:
                # Upscale more aggressively for the lower region
                lh, lw = lower_crop.shape[:2]
                lower_scale = max(400 / max(lh, 1), 400 / max(lw, 1), 2.0)
                lower_scale = min(lower_scale, 6.0)
                lower_upscaled = cv2.resize(
                    lower_crop,
                    (int(lw * lower_scale), int(lh * lower_scale)),
                    interpolation=cv2.INTER_CUBIC
                )
                lower_plates = self.detect(lower_upscaled)
                if lower_plates:
                    # Adjust bbox: offset by the crop position within the vehicle
                    ls_x = lw / lower_upscaled.shape[1]
                    ls_y = lh / lower_upscaled.shape[0]
                    for p in lower_plates:
                        p["bbox"][0] = int(p["bbox"][0] * ls_x)
                        p["bbox"][1] = int(p["bbox"][1] * ls_y) + (crop_h - lower_h)
                        p["bbox"][2] = int(p["bbox"][2] * ls_x)
                        p["bbox"][3] = int(p["bbox"][3] * ls_y) + (crop_h - lower_h)
                    plates = lower_plates

        # Strategy 3: If still nothing, try with enhanced contrast
        if not plates:
            gray = cv2.cvtColor(vehicle_crop, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            enhanced = clahe.apply(gray)
            enhanced_bgr = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
            enh_h, enh_w = enhanced_bgr.shape[:2]
            enh_scale = max(400 / max(enh_h, 1), 400 / max(enh_w, 1), 2.0)
            enh_scale = min(enh_scale, 5.0)
            enhanced_up = cv2.resize(
                enhanced_bgr,
                (int(enh_w * enh_scale), int(enh_h * enh_scale)),
                interpolation=cv2.INTER_CUBIC
            )
            plates = self.detect(enhanced_up)

        # Strategy 4: Fallback to Haar Cascades (ensemble approach)
        if not plates and not self.haar_cascade.empty():
            gray = cv2.cvtColor(vehicle_crop, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            gray_clahe = clahe.apply(gray)
            
            # Detect multi-scale tries different sizes
            haar_rects = self.haar_cascade.detectMultiScale(
                gray_clahe, scaleFactor=1.05, minNeighbors=3, minSize=(30, 10)
            )
            
            for (hx, hy, hw, hh) in haar_rects:
                # Add a little padding around the haar detection
                pad_x = int(hw * 0.1)
                pad_y = int(hh * 0.2)
                hx1 = max(0, hx - pad_x)
                hy1 = max(0, hy - pad_y)
                hx2 = min(crop_w, hx + hw + pad_x)
                hy2 = min(crop_h, hy + hh + pad_y)
                
                h_crop = vehicle_crop[hy1:hy2, hx1:hx2]
                if h_crop.size > 0:
                    plates.append({
                        "bbox": [hx1, hy1, hx2, hy2],
                        "confidence": 0.3, # Arbitrary lower confidence for Haar as it can false positive
                        "crop": h_crop,
                    })

            if plates:
                logger.debug(f"Haar cascade detected {len(plates)} potential plates as fallback.")
                # We need to map these back using the same logic as the initial strategy.
                # Here, we swap the scale trick below to effectively not scale since Haar was run on generic crop
                vehicle_crop_upscaled = vehicle_crop

        # Strategy 5: Hugging Face YOLOS model
        if not plates and self.yolos_available:
            try:
                rgb_crop = cv2.cvtColor(vehicle_crop, cv2.COLOR_BGR2RGB)
                inputs = self.yolos_processor(images=rgb_crop, return_tensors="pt")
                if torch.cuda.is_available():
                    inputs = {k: v.to('cuda') for k, v in inputs.items()}
                
                with torch.no_grad():
                    outputs = self.yolos_model(**inputs)
                
                # Target sizes for rescaling bboxes back to crop size
                target_sizes = torch.tensor([rgb_crop.shape[:2]])
                if torch.cuda.is_available():
                    target_sizes = target_sizes.to('cuda')
                
                results = self.yolos_processor.post_process_object_detection(outputs, threshold=0.15, target_sizes=target_sizes)[0]
                
                for score, label, box in zip(results["scores"], results["labels"], results["boxes"]):
                    box = [round(i, 2) for i in box.tolist()]
                    tx1, ty1, tx2, ty2 = map(int, box)
                    
                    tx1 = max(0, tx1)
                    ty1 = max(0, ty1)
                    tx2 = min(crop_w, tx2)
                    ty2 = min(crop_h, ty2)
                    
                    t_crop = vehicle_crop[ty1:ty2, tx1:tx2]
                    if t_crop.size > 0:
                        plates.append({
                            "bbox": [tx1, ty1, tx2, ty2],
                            "confidence": score.item(),
                            "crop": t_crop,
                        })
                
                if plates:
                    logger.debug(f"Hugging Face YOLOS cascade detected {len(plates)} potential plates.")
                    vehicle_crop_upscaled = vehicle_crop

            except Exception as e:
                logger.debug(f"YOLOS fallback failed: {e}")

        # Convert back to full-frame coords (account for scaling)
        scale_x = (vx2 - vx1) / vehicle_crop_upscaled.shape[1]
        scale_y = (vy2 - vy1) / vehicle_crop_upscaled.shape[0]
        for p in plates:
            p["bbox"][0] = int(p["bbox"][0] * scale_x) + vx1
            p["bbox"][1] = int(p["bbox"][1] * scale_y) + vy1
            p["bbox"][2] = int(p["bbox"][2] * scale_x) + vx1
            p["bbox"][3] = int(p["bbox"][3] * scale_y) + vy1
            # Re-crop from original frame at full resolution
            bx1, by1, bx2, by2 = p["bbox"]
            bx1, by1 = max(0, bx1), max(0, by1)
            bx2, by2 = min(w, bx2), min(h, by2)
            p["crop"] = frame[by1:by2, bx1:bx2]

        return plates

    def detect_on_full_frame(self, frame: np.ndarray) -> list[dict]:
        """
        Run plate detection on the full frame (fallback).
        Useful when vehicle crops are too small.
        """
        return self.detect(frame)