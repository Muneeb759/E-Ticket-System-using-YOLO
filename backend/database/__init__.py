from .db import (
    init_db,
    insert_event, get_all_events, get_counts_by_type, get_hourly_counts, clear_all_events,
    insert_log, get_logs, clear_logs,
    insert_or_update_plate, get_all_plates, search_plates, clear_plates,
)
