# tests/test_pipeline.py
# Unit tests for core pipeline modules
# Run with:  pytest tests/ -v

import sys
import numpy as np
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# ── Fixtures ───────────────────────────────────────────────────────────────

@pytest.fixture
def blank_frame():
    """640x480 black frame."""
    return np.zeros((480, 640, 3), dtype=np.uint8)


@pytest.fixture
def sample_detection():
    return {
        "bbox":       [100, 100, 300, 250],
        "confidence": 0.85,
        "class_id":   2,
        "label":      "car",
        "track_id":   1,
    }


@pytest.fixture
def sample_detections():
    return [
        {"bbox": [100, 100, 300, 250], "confidence": 0.85, "class_id": 2,  "label": "car",        "track_id": 1},
        {"bbox": [350, 150, 550, 350], "confidence": 0.78, "class_id": 7,  "label": "truck",      "track_id": 2},
        {"bbox": [50,  200, 150, 300], "confidence": 0.70, "class_id": 3,  "label": "motorcycle", "track_id": 3},
    ]


# ── Line Crossing Tests ────────────────────────────────────────────────────

class TestLineCrossingDetector:

    def test_no_crossing_same_side(self, sample_detection):
        from core.line_crossing import LineCrossingDetector
        detector = LineCrossingDetector(line_y=300)

        # Both positions above the line
        det = dict(sample_detection)
        det["bbox"] = [100, 100, 300, 200]   # centroid y = 150 (above 300)

        detector.update([det])
        det["bbox"] = [100, 110, 300, 210]   # centroid y = 160 (still above)
        events = detector.update([det])

        assert events == []

    def test_crossing_top_to_bottom(self, sample_detection):
        from core.line_crossing import LineCrossingDetector
        detector = LineCrossingDetector(line_y=300, min_frames=2)

        det = dict(sample_detection)

        # Frame 1: centroid above line (y=150)
        det["bbox"] = [100, 50, 300, 250]
        detector.update([det])

        # Frame 2: centroid below line (y=380)
        det["bbox"] = [100, 280, 300, 480]
        events = detector.update([det])

        assert len(events) == 1
        assert events[0]["direction"] == "down"
        assert events[0]["track_id"] == 1

    def test_no_double_count(self, sample_detection):
        from core.line_crossing import LineCrossingDetector
        detector = LineCrossingDetector(line_y=300, min_frames=2)

        det = dict(sample_detection)

        # Cross once
        det["bbox"] = [100, 50, 300, 250]
        detector.update([det])
        det["bbox"] = [100, 280, 300, 480]
        events1 = detector.update([det])

        # Continue below — should NOT fire again
        det["bbox"] = [100, 300, 300, 500]
        events2 = detector.update([det])

        assert len(events1) == 1
        assert len(events2) == 0

    def test_multiple_tracks_independent(self, sample_detections):
        from core.line_crossing import LineCrossingDetector
        detector = LineCrossingDetector(line_y=300, min_frames=2)

        # Frame 1: all above
        dets = [dict(d) for d in sample_detections]
        for d in dets:
            d["bbox"] = [d["bbox"][0], 50, d["bbox"][2], 200]
        detector.update(dets)

        # Frame 2: all below
        for d in dets:
            d["bbox"] = [d["bbox"][0], 310, d["bbox"][2], 460]
        events = detector.update(dets)

        assert len(events) == 3

    def test_reset_clears_state(self, sample_detection):
        from core.line_crossing import LineCrossingDetector
        detector = LineCrossingDetector(line_y=300, min_frames=2)

        det = dict(sample_detection)
        det["bbox"] = [100, 50, 300, 250]
        detector.update([det])

        detector.reset()
        assert detector._tracks == {}


# ── OCR Pre-processing Tests ───────────────────────────────────────────────

class TestOCREngine:

    def test_clean_text_removes_special_chars(self):
        from core.ocr_engine import OCREngine
        with patch("easyocr.Reader"):        # don't actually load model
            engine = OCREngine.__new__(OCREngine)
            engine.reader = MagicMock()

            assert engine._clean("ABC-123") == "ABC-123"
            assert engine._clean("ab!c@123") == "ABC123"
            assert engine._clean("AB") == ""   # too short

    def test_preprocess_returns_grayscale_like(self, blank_frame):
        from core.ocr_engine import OCREngine
        with patch("easyocr.Reader"):
            engine = OCREngine.__new__(OCREngine)
            engine.reader = MagicMock()

            plate = np.random.randint(0, 255, (40, 120, 3), dtype=np.uint8)
            result = engine._preprocess(plate)

            assert result.ndim == 2                  # grayscale
            assert result.dtype == np.uint8

    def test_read_plate_empty_image_returns_unknown(self):
        from core.ocr_engine import OCREngine
        with patch("easyocr.Reader"):
            engine = OCREngine.__new__(OCREngine)
            engine.reader = MagicMock(return_value=MagicMock())

            result = engine.read_plate(np.array([]))
            assert result == "UNKNOWN"


# ── Database Tests ─────────────────────────────────────────────────────────

class TestDatabase:

    def test_insert_and_retrieve(self, tmp_path, monkeypatch):
        # Use a temp DB so tests don't pollute production DB
        temp_db = f"sqlite:///{tmp_path}/test.db"
        import database.db as db_module
        monkeypatch.setattr(db_module, "DATABASE_URL", temp_db)

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        engine = create_engine(temp_db, connect_args={"check_same_thread": False})
        db_module.Base.metadata.create_all(engine)
        db_module.engine = engine
        db_module.SessionLocal = sessionmaker(bind=engine)

        event = db_module.insert_event(
            vehicle_type="truck",
            plate_number="ABC-123",
            track_id=99,
            confidence=0.92,
            video_source="test.mp4",
        )
        assert event.id is not None
        assert event.vehicle_type == "truck"
        assert event.plate_number == "ABC-123"

    def test_get_counts_by_type(self, tmp_path, monkeypatch):
        temp_db = f"sqlite:///{tmp_path}/test2.db"
        import database.db as db_module
        monkeypatch.setattr(db_module, "DATABASE_URL", temp_db)

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        engine = create_engine(temp_db, connect_args={"check_same_thread": False})
        db_module.Base.metadata.create_all(engine)
        db_module.engine = engine
        db_module.SessionLocal = sessionmaker(bind=engine)

        db_module.insert_event("car",   "XY-001", confidence=0.9)
        db_module.insert_event("car",   "XY-002", confidence=0.8)
        db_module.insert_event("truck", "ZZ-100", confidence=0.7)

        counts = db_module.get_counts_by_type()
        assert counts["car"]   == 2
        assert counts["truck"] == 1


# ── Drawing Utility Tests ──────────────────────────────────────────────────

class TestDrawingUtils:

    def test_draw_bbox_does_not_crash(self, blank_frame):
        from utils.drawing import draw_bbox
        result = draw_bbox(blank_frame, [10, 10, 200, 150], "car", track_id=1, conf=0.9)
        assert result.shape == blank_frame.shape

    def test_draw_virtual_line(self, blank_frame):
        from utils.drawing import draw_virtual_line
        result = draw_virtual_line(blank_frame, line_y=240)
        # The line pixel at y=240 should be non-zero (yellow)
        assert result[240, 320, 1] > 0   # green channel of yellow

    def test_draw_hud(self, blank_frame):
        from utils.drawing import draw_hud
        counts = {"car": 3, "truck": 1}
        result = draw_hud(blank_frame, counts, total=4, fps=25.0)
        assert result is not None


# ── Config Tests ───────────────────────────────────────────────────────────

class TestConfig:

    def test_vehicle_classes_complete(self):
        from config.settings import VEHICLE_CLASSES
        labels = set(VEHICLE_CLASSES.values())
        assert "car"        in labels
        assert "truck"      in labels
        assert "bus"        in labels
        assert "motorcycle" in labels

    def test_line_ratio_in_range(self):
        from config.settings import LINE_POSITION_RATIO
        assert 0.0 < LINE_POSITION_RATIO < 1.0

    def test_output_dirs_exist(self):
        from config.settings import OUTPUT_DIR, LOG_DIR, MODEL_DIR
        assert OUTPUT_DIR.exists()
        assert LOG_DIR.exists()
        assert MODEL_DIR.exists()
