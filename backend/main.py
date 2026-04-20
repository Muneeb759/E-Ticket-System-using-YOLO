# main.py
# CLI entry point — run the full pipeline on a video file
# without the Streamlit dashboard (useful for headless/server runs)
#
# Usage:
#   python main.py --video data/videos/traffic.mp4
#   python main.py --video data/videos/traffic.mp4 --line 0.6 --show

import argparse
import sys
import cv2
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from loguru import logger
from config.settings import VIDEO_DIR, LINE_POSITION_RATIO
from core.video_processor import VideoProcessor


def parse_args():
    parser = argparse.ArgumentParser(
        description="Smart City Traffic Monitor — CLI Runner"
    )
    parser.add_argument(
        "--video", "-v",
        type=str,
        required=True,
        help="Path to video file (relative or absolute)",
    )
    parser.add_argument(
        "--line", "-l",
        type=float,
        default=LINE_POSITION_RATIO,
        help=f"Virtual line position as fraction of frame height (default: {LINE_POSITION_RATIO})",
    )
    parser.add_argument(
        "--show", "-s",
        action="store_true",
        help="Show annotated video in a window (requires display)",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not save annotated output video",
    )
    return parser.parse_args()

def main():
    args = parse_args()

    # Resolve video path
    video_path = Path(args.video)
    if not video_path.is_absolute():
        video_path = ROOT / video_path
    if not video_path.exists():
        # try inside data/videos/
        fallback = VIDEO_DIR / args.video
        if fallback.exists():
            video_path = fallback
        else:
            logger.error(f"Video not found: {video_path}")
            sys.exit(1)

    # Override save setting if --no-save passed
    if args.no_save:
        import config.settings as cfg
        cfg.SAVE_OUTPUT_VIDEO = False

    logger.info(f"Starting pipeline on: {video_path}")
    logger.info(f"Virtual line at: {args.line * 100:.0f}% of frame height")

    processor = VideoProcessor(
        video_path=str(video_path),
        line_ratio=args.line,
        show_display=args.show,
    )

    try:
        for frame, stats in processor.process():
            fn    = stats["frame_number"]
            total = stats["total_frames"]
            fps   = stats["fps"]
            cross = stats["total_crossed"]

            # Progress log every 50 processed frames
            if fn % 50 == 0:
                pct = (fn / total * 100) if total else 0
                logger.info(
                    f"Frame {fn}/{total} ({pct:.1f}%) | "
                    f"FPS: {fps} | Crossed: {cross} | "
                    f"Counts: {stats['vehicle_counts']}"
                )

            if args.show:
                cv2.imshow("Smart City Traffic Monitor", frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    logger.info("User pressed Q — stopping.")
                    processor.stop()
                    break

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
        processor.stop()

    finally:
        if args.show:
            cv2.destroyAllWindows()

    # Final summary
    counts = processor.vehicle_counts
    total  = processor.total_crossed
    logger.success("=" * 50)
    logger.success(f"PROCESSING COMPLETE")
    logger.success(f"Total vehicles crossed line: {total}")
    for label, cnt in counts.items():
        logger.success(f"  {label:12s}: {cnt}")
    logger.success("=" * 50)
    logger.info("Results saved to database. Run dashboard to view analytics.")


if __name__ == "__main__":
    main()
