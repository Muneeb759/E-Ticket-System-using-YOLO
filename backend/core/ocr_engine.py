# core/ocr_engine.py
# EasyOCR-based license plate text extractor
# Pre-processes the plate crop before OCR to improve accuracy.
# Tries multiple preprocessing strategies and picks the best result.

from __future__ import annotations
import re
import cv2
import numpy as np
import easyocr
import pytesseract
from loguru import logger
import torch
try:
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
except ImportError:
    TrOCRProcessor = None
    VisionEncoderDecoderModel = None

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import OCR_LANGUAGES, OCR_GPU, OCR_MIN_CONFIDENCE, PLATE_ALLOWED_CHARS


class OCREngine:
    """
    Wraps EasyOCR and applies plate-specific pre-processing + text cleanup.
    Uses multiple preprocessing strategies and picks the best result.
    """

    def __init__(self):
        logger.info("Initialising EasyOCR (first run downloads language model ~100 MB)...")
        self.reader = easyocr.Reader(OCR_LANGUAGES, gpu=OCR_GPU)
        
        # Test if PyTesseract is available (requires binary)
        self.tesseract_available = False
        try:
            # Check if tesseract is in PATH
            pytesseract.get_tesseract_version()
            self.tesseract_available = True
        except Exception:
            # Fallback for common Windows installation paths
            common_windows_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Users\munee\AppData\Local\Tesseract-OCR\tesseract.exe",
            ]
            for path in common_windows_paths:
                if Path(path).exists():
                    pytesseract.pytesseract.tesseract_cmd = path
                    self.tesseract_available = True
                    break
        
        if self.tesseract_available:
            ver = pytesseract.get_tesseract_version()
            logger.info(f"PyTesseract available (version {ver}). Will run in ensemble mode.")
        else:
            logger.warning("Tesseract binary NOT FOUND. Only EasyOCR will be used. For high accuracy, install Tesseract from: https://github.com/UB-Mannheim/tesseract/wiki")

        # Load HuggingFace TrOCR (Transformer OCR)
        self.trocr_available = False
        if TrOCRProcessor and VisionEncoderDecoderModel:
            try:
                logger.info("Initialising Hugging Face TrOCR (microsoft/trocr-base-printed)...")
                self.trocr_processor = TrOCRProcessor.from_pretrained('microsoft/trocr-base-printed')
                self.trocr_model = VisionEncoderDecoderModel.from_pretrained('microsoft/trocr-base-printed')
                self.trocr_model.eval()
                if OCR_GPU and torch.cuda.is_available():
                    self.trocr_model.to('cuda')
                self.trocr_available = True
                logger.success("TrOCR successfully loaded into ensemble.")
            except Exception as e:
                logger.warning(f"Failed to load TrOCR: {e}")
        else:
            logger.debug("TrOCR skipped (transformers not installed).")

        # Mapping dictionaries for common OCR character swaps
        self.dict_char_to_int = {'O': '0', 'I': '1', 'J': '3', 'L': '4', 'S': '5', 'G': '6', 'B': '8'}
        self.dict_int_to_char = {'0': 'O', '1': 'I', '2': 'Z', '5': 'S', '8': 'B'}

        logger.success("OCR Engine ready.")

    # ── Public API ────────────────────────────────────────────────────────

    def read_plate(self, plate_crop: np.ndarray) -> str:
        """
        Extract text from a plate crop image.

        Returns cleaned plate string, or "UNKNOWN" if nothing confident found.
        Uses multiple preprocessing strategies and picks the best result.
        """
        if plate_crop is None or plate_crop.size == 0:
            return "UNKNOWN"

        # Try multiple preprocessing approaches and pick the best from both OCR engines
        candidates = []

        for preprocessed, strategy_name in self._get_preprocessed_variants(plate_crop):
            # 1. EasyOCR
            try:
                results = self.reader.readtext(preprocessed, detail=1)
                for (_, text, conf) in results:
                    cleaned = self._clean(text)
                    if cleaned and conf >= 0.15:  # low initial threshold, we'll pick best
                        candidates.append((cleaned, conf, f"easyocr_{strategy_name}"))
            except Exception as e:
                logger.debug(f"EasyOCR strategy {strategy_name} failed: {e}")

            # 2. PyTesseract (if available) runs on same variants
            if self.tesseract_available:
                try:
                    # Config: assume standard text line, mostly alphanumeric
                    custom_config = r'--oem 3 --psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-'
                    text = pytesseract.image_to_string(preprocessed, config=custom_config)
                    cleaned = self._clean(text)
                    if cleaned:
                        score = 0.50
                        if 4 <= len(cleaned) <= 8 and any(c.isdigit() for c in cleaned):
                            score = 0.75 # strong candidate
                        candidates.append((cleaned, score, f"tesseract_{strategy_name}"))
                except Exception as e:
                    logger.debug(f"PyTesseract strategy {strategy_name} failed: {e}")

            # 3. TrOCR (Hugging Face Transformers)
            if self.trocr_available:
                try:
                    rgb_img = cv2.cvtColor(preprocessed, cv2.COLOR_BGR2RGB)
                    pixel_values = self.trocr_processor(images=rgb_img, return_tensors="pt").pixel_values
                    if OCR_GPU and torch.cuda.is_available():
                        pixel_values = pixel_values.to('cuda')
                    
                    with torch.no_grad():
                        generated_ids = self.trocr_model.generate(pixel_values)
                    
                    text = self.trocr_processor.batch_decode(generated_ids, skip_special_tokens=True)[0]
                    cleaned = self._clean(text)
                    if cleaned:
                        score = 0.60
                        if 4 <= len(cleaned) <= 8 and any(c.isdigit() for c in cleaned):
                            score = 0.85 # incredibly strong candidate from transformer
                        candidates.append((cleaned, score, f"trocr_{strategy_name}"))
                except Exception as e:
                    logger.debug(f"TrOCR strategy {strategy_name} failed: {e}")

        if not candidates:
            return "UNKNOWN"

        # Sort by confidence/score, pick the best
        candidates.sort(key=lambda x: x[1], reverse=True)
        best_text, best_conf, best_strategy = candidates[0]

        # If best confidence is still too low, discard
        if best_conf < OCR_MIN_CONFIDENCE:
            return "UNKNOWN"

        # Format validation and correction (based on ABC-123 pattern)
        best_text = self._format_license(best_text)
        
        plate_text = best_text.upper()
        logger.debug(f"OCR result: {plate_text} (conf={best_conf:.2f}, strategy={best_strategy})")
        return plate_text

    # ── Pre-processing variants ───────────────────────────────────────────

    def _get_preprocessed_variants(self, img: np.ndarray) -> list[tuple[np.ndarray, str]]:
        """
        Generate multiple preprocessed versions of the plate crop.
        Each approach works better in different lighting/resolution conditions.
        """
        variants = []
        img_resized = self._resize_plate(img, target_height=80)
        variants.append((img_resized, "raw_resized"))

        gray = cv2.cvtColor(img_resized, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray_clahe = clahe.apply(gray)
        variants.append((gray_clahe, "gray_clahe"))

        blur = cv2.GaussianBlur(gray, (3, 3), 0)
        _, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        variants.append((otsu, "otsu"))

        kernel = np.array([[-1, -1, -1], [-1, 9, -1], [-1, -1, -1]])
        sharpened = cv2.filter2D(img_resized, -1, kernel)
        sharp_gray = cv2.cvtColor(sharpened, cv2.COLOR_BGR2GRAY)
        variants.append((sharp_gray, "sharpened"))

        h = img.shape[0]
        if h < 40:
            img_large = self._resize_plate(img, target_height=120)
            variants.append((img_large, "large_resize"))
            gray_large = cv2.cvtColor(img_large, cv2.COLOR_BGR2GRAY)
            clahe_large = clahe.apply(gray_large)
            variants.append((clahe_large, "large_gray_clahe"))

        return variants

    def _resize_plate(self, img: np.ndarray, target_height: int = 80) -> np.ndarray:
        """Resize plate crop to target height while maintaining aspect ratio."""
        h, w = img.shape[:2]
        if h <= 0 or w <= 0:
            return img
        scale = target_height / h
        new_w = max(1, int(w * scale))
        return cv2.resize(img, (new_w, target_height), interpolation=cv2.INTER_CUBIC)

    # ── Text cleanup ──────────────────────────────────────────────────────

    def _clean(self, text: str) -> str:
        """
        Keep only alphanumeric chars and hyphens.
        Filter out watermarks and non-plate text.
        Minimum 2 chars to be a valid plate fragment.
        """
        text = text.upper().strip()

        # Filter out common watermarks
        watermark_words = {
            "GETTY", "IMAGES", "GETTYIMAGES", "SHUTTERSTOCK",
            "ALAMY", "DREAMSTIME", "ISTOCK", "ADOBE", "STOCK",
            "WATERMARK", "SAMPLE", "PREVIEW", "COPYRIGHT",
        }
        if text in watermark_words or any(w in text for w in watermark_words):
            return ""

        text = text.replace(" ", "")
        cleaned = "".join(c for c in text if c in PLATE_ALLOWED_CHARS)

        # License plates typically contain at least one digit
        if not any(c.isdigit() for c in cleaned):
            return ""

        # Discard strings that are too short (false positive "OO", "I1") or too long
        if len(cleaned) < 4 or len(cleaned) > 9:
            return ""

        return cleaned

    def _format_license(self, text: str) -> str:
        """
        Force characters to be letters or numbers based on expected ABC-123 format
        ONLY if the plate seems to follow a mixed format.
        """
        text_clean = text.replace("-", "")
        
        # If it's pure digits (like many UAE plates), leave it alone!
        if text_clean.isdigit():
            return text_clean

        if len(text_clean) != 6:
            return text

        res = ""
        # Expected mapping: 0,1,2 -> Letters; 3,4,5 -> Digits
        mapping = {0: 'L', 1: 'L', 2: 'L', 3: 'D', 4: 'D', 5: 'D'}

        for i in range(6):
            char = text_clean[i]
            expected = mapping[i]

            if expected == 'L' and char.isdigit():
                res += self.dict_int_to_char.get(char, char)
            elif expected == 'D' and char.isalpha():
                res += self.dict_char_to_int.get(char, char)
            else:
                res += char

        return f"{res[:3]}-{res[3:]}"

    def _is_valid_format(self, text: str) -> bool:
        """Checks if text matches ABC-123 or ABC123."""
        return bool(re.match(r'^[A-Z]{3}-?\d{3}$', text))

