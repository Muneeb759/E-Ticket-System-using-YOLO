# dashboard/app.py
# Streamlit Dashboard — Smart City Traffic Monitoring System
#
# Run with:  streamlit run dashboard/app.py

import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── Path setup ─────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings     import VIDEO_DIR, OUTPUT_DIR, LINE_POSITION_RATIO
from database.db         import (
    init_db,
    get_all_events, get_counts_by_type, clear_all_events,
    get_logs, insert_log, clear_logs,
    get_all_plates, search_plates, clear_plates,
)
from core.video_processor import VideoProcessor

# ── Page config ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Smart City — Traffic Monitor",
    page_icon="🚦",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()


# ══════════════════════════════════════════════════════════════════════════
# Session state helpers
# ══════════════════════════════════════════════════════════════════════════
def _init_state():
    defaults = {
        "processing":     False,
        "processor":      None,
        "cap":            None,
        "frame":          None,
        "stats":          {},
        "stop_requested": False,
        "video_done":     False,
        "frame_num":      0,
        "selected_video": None,
        "line_ratio":     LINE_POSITION_RATIO,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init_state()


# ══════════════════════════════════════════════════════════════════════════
# Sidebar
# ══════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.title("🚦 Traffic Monitor")
    st.markdown("---")

    st.subheader("📂 Video Source")
    video_files = sorted(VIDEO_DIR.glob("*.mp4")) + sorted(VIDEO_DIR.glob("*.avi"))
    video_names = [v.name for v in video_files]

    if not video_names:
        st.warning("No videos found in `data/videos/`.\nAdd an `.mp4` or `.avi` file to get started.")
        selected_video = None
    else:
        selected_video = st.selectbox("Select video", video_names)

    st.markdown("---")
    st.subheader("⚙️ Settings")
    line_ratio = st.slider(
        "Virtual line position",
        min_value=0.2, max_value=0.9,
        value=LINE_POSITION_RATIO, step=0.05,
        help="Fraction of frame height (0 = top, 1 = bottom)",
    )

    st.markdown("---")
    col_start, col_stop = st.columns(2)

    with col_start:
        start_btn = st.button(
            "▶ Start",
            disabled=st.session_state.processing or selected_video is None,
            use_container_width=True,
            type="primary",
        )

    with col_stop:
        stop_btn = st.button(
            "⏹ Stop",
            disabled=not st.session_state.processing,
            use_container_width=True,
        )

    st.markdown("---")
    if st.button("🗑 Clear Database", use_container_width=True):
        clear_all_events()
        clear_logs()
        clear_plates()
        st.success("All tables cleared.")

    st.markdown("---")
    st.caption("Phase 1 — Local Processing\nSQL Server: localhost\\SQLEXPRESS")


# ══════════════════════════════════════════════════════════════════════════
# Start / Stop logic  (NO background thread — runs in Streamlit loop)
# ══════════════════════════════════════════════════════════════════════════

# ── STOP pressed ───────────────────────────────────────────────────────────
if stop_btn and st.session_state.processing:
    st.session_state.stop_requested = True
    # Cleanup
    processor = st.session_state.get("processor")
    if processor:
        processor.stop()
    cap = st.session_state.get("cap")
    if cap and cap.isOpened():
        cap.release()
    st.session_state.processing = False
    st.session_state.processor  = None
    st.session_state.cap        = None
    st.session_state.video_done = True
    insert_log("INFO", "Processing stopped by user", "dashboard")
    st.rerun()

# ── START pressed ──────────────────────────────────────────────────────────
if start_btn and selected_video:
    st.session_state.stop_requested = False
    st.session_state.processing     = True
    st.session_state.video_done     = False
    st.session_state.frame          = None
    st.session_state.stats          = {}
    st.session_state.frame_num      = 0
    st.session_state.selected_video = selected_video
    st.session_state.line_ratio     = line_ratio

    # Create processor and hold the video capture in session state
    video_path = str(VIDEO_DIR / selected_video)
    processor  = VideoProcessor(video_path=video_path, line_ratio=line_ratio)
    st.session_state.processor = processor

    # Create the generator and store it
    st.session_state._generator = processor.process()

    insert_log("INFO", f"Started processing: {selected_video}", "dashboard")
    st.rerun()


# ══════════════════════════════════════════════════════════════════════════
# Process frames in batches (runs inside Streamlit's main thread)
# ══════════════════════════════════════════════════════════════════════════
BATCH_SIZE = 5  # frames per rerun cycle

if st.session_state.processing and not st.session_state.stop_requested:
    gen = st.session_state.get("_generator")
    if gen:
        try:
            for _ in range(BATCH_SIZE):
                frame, stats = next(gen)
                st.session_state.frame = frame
                st.session_state.stats = stats
                st.session_state.frame_num = stats.get("frame_number", 0)
        except StopIteration:
            # Video finished naturally
            st.session_state.processing = False
            st.session_state.video_done = True
            st.session_state._generator = None
            insert_log("INFO", "Processing completed", "dashboard")


# ══════════════════════════════════════════════════════════════════════════
# Main layout
# ══════════════════════════════════════════════════════════════════════════
st.title("🏙️ Smart City — AI Traffic Monitoring")

tab_live, tab_analytics, tab_logs, tab_plates, tab_events = st.tabs(
    ["📹 Live Feed", "📊 Analytics", "📋 App Logs", "🔢 License Plates", "📝 Vehicle Events"]
)


# ── Tab 1: Live Feed ───────────────────────────────────────────────────────
with tab_live:
    if st.session_state.processing:
        status_col, frame_col = st.columns([1, 3])

        with status_col:
            stats = st.session_state.get("stats", {})
            st.metric("Total Crossed", stats.get("total_crossed", 0))
            st.metric("Processing FPS", stats.get("fps", 0))

            frame_num   = stats.get("frame_number", 0)
            total_frames = stats.get("total_frames", 1)
            progress    = min(frame_num / max(total_frames, 1), 1.0)
            st.progress(progress, text=f"Frame {frame_num}/{total_frames}")

            counts = stats.get("vehicle_counts", {})
            if counts:
                st.markdown("**Class Counts**")
                for label, cnt in counts.items():
                    icon = {"car": "🚗", "truck": "🚛", "bus": "🚌", "motorcycle": "🏍️"}.get(label, "🚙")
                    st.metric(f"{icon} {label.capitalize()}", cnt)

            recent = stats.get("recent_events", [])
            if recent:
                st.markdown("**Recent Crossings**")
                for ev in recent[:5]:
                    st.info(
                        f"🚗 {ev['label']} #{ev.get('track_id','?')} | "
                        f"Plate: `{ev.get('plate','?')}` | "
                        f"Dir: {ev.get('direction','?')}"
                    )

        with frame_col:
            frame = st.session_state.get("frame")
            if frame is not None:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                st.image(rgb, channels="RGB", use_container_width=True)
            else:
                st.info("⏳ Waiting for first frame...")

        # Auto-refresh while processing — small sleep to avoid hammering
        time.sleep(0.05)
        st.rerun()

    else:
        if st.session_state.get("video_done"):
            st.success("✅ Processing complete. See Analytics, Logs, and License Plates tabs.")
            # Show last frame if available
            frame = st.session_state.get("frame")
            if frame is not None:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                st.image(rgb, channels="RGB", use_container_width=True, caption="Last processed frame")
        else:
            st.info("Select a video and press ▶ Start to begin.")
            st.markdown("""
            **Quick start:**
            1. Drop an `.mp4` or `.avi` file into `data/videos/`
            2. Select it from the sidebar
            3. Adjust the virtual line position if needed
            4. Press **▶ Start**
            """)


# ── Tab 2: Analytics ───────────────────────────────────────────────────────
with tab_analytics:
    st.subheader("Traffic Analytics")

    counts = get_counts_by_type()
    total  = sum(counts.values())

    if not counts:
        st.info("No data yet. Run the processor on a video first.")
    else:
        # KPI row
        kpi_cols = st.columns(5)
        kpi_cols[0].metric("Total Vehicles", total)
        for i, (label, cnt) in enumerate(counts.items(), start=1):
            if i < 5:
                icon = {"car": "🚗", "truck": "🚛", "bus": "🚌", "motorcycle": "🏍️"}.get(label, "🚙")
                kpi_cols[i].metric(f"{icon} {label.capitalize()}", cnt)

        st.markdown("---")

        col_pie, col_bar = st.columns(2)

        with col_pie:
            st.markdown("**Vehicle Type Distribution**")
            fig = px.pie(
                names=list(counts.keys()),
                values=list(counts.values()),
                color_discrete_sequence=px.colors.qualitative.Set3,
                hole=0.4,
            )
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10))
            st.plotly_chart(fig, use_container_width=True)

        with col_bar:
            st.markdown("**Vehicle Count by Type**")
            fig2 = px.bar(
                x=list(counts.keys()),
                y=list(counts.values()),
                labels={"x": "Vehicle Type", "y": "Count"},
                color=list(counts.keys()),
                color_discrete_sequence=px.colors.qualitative.Set3,
            )
            fig2.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
            st.plotly_chart(fig2, use_container_width=True)


# ── Tab 3: App Logs ───────────────────────────────────────────────────────
with tab_logs:
    st.subheader("Application Logs")

    log_col1, log_col2 = st.columns([2, 1])
    with log_col2:
        level_filter = st.selectbox("Filter by level", ["ALL", "INFO", "WARNING", "ERROR"])

    logs = get_logs(limit=200, level=None if level_filter == "ALL" else level_filter)

    if not logs:
        st.info("No logs recorded yet.")
    else:
        df_logs = pd.DataFrame(logs)[["id", "level", "message", "source", "timestamp"]]
        df_logs.columns = ["ID", "Level", "Message", "Source", "Timestamp"]

        # Color-code log levels
        st.dataframe(df_logs, use_container_width=True, height=400)

        csv_logs = df_logs.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇ Download Logs CSV",
            data=csv_logs,
            file_name="app_logs.csv",
            mime="text/csv",
        )


# ── Tab 4: License Plates ─────────────────────────────────────────────────
with tab_plates:
    st.subheader("🔢 License Plate Registry")

    plate_search = st.text_input("🔍 Search plate number", key="plate_search")

    if plate_search:
        plates = search_plates(plate_search)
    else:
        plates = get_all_plates(limit=500)

    if not plates:
        st.info("No license plates detected yet." if not plate_search else "No plates matching your search.")
    else:
        df_plates = pd.DataFrame(plates)[
            ["id", "plate_number", "vehicle_type", "first_seen", "last_seen", "occurrence_count", "video_source"]
        ]
        df_plates.columns = ["ID", "Plate Number", "Vehicle Type", "First Seen", "Last Seen", "Times Seen", "Source"]

        # Summary metrics
        pcols = st.columns(3)
        pcols[0].metric("Total Unique Plates", len(df_plates))
        pcols[1].metric("Total Detections", df_plates["Times Seen"].sum())
        if len(df_plates) > 0:
            pcols[2].metric("Most Frequent", df_plates.loc[df_plates["Times Seen"].idxmax(), "Plate Number"])

        st.dataframe(df_plates, use_container_width=True, height=400)

        csv_plates = df_plates.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇ Download Plates CSV",
            data=csv_plates,
            file_name="license_plates.csv",
            mime="text/csv",
        )


# ── Tab 5: Vehicle Events (crossing log) ──────────────────────────────────
with tab_events:
    st.subheader("Vehicle Log — Line Crossings")

    events = get_all_events(limit=500)
    if not events:
        st.info("No events recorded yet.")
    else:
        df = pd.DataFrame(events)[
            ["id", "vehicle_type", "plate_number", "timestamp", "track_id", "confidence", "video_source"]
        ]
        df.columns = ["ID", "Vehicle Type", "Plate Number", "Timestamp", "Track ID", "Conf", "Source"]

        # Search / filter
        search = st.text_input("🔍 Search plate or vehicle type", key="event_search")
        if search:
            mask = (
                df["Plate Number"].str.contains(search, case=False, na=False) |
                df["Vehicle Type"].str.contains(search, case=False, na=False)
            )
            df = df[mask]

        st.dataframe(df, use_container_width=True, height=500)

        # Download
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇ Download CSV",
            data=csv,
            file_name="vehicle_log.csv",
            mime="text/csv",
        )
