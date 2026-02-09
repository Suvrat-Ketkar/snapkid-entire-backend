from datetime import datetime
import os

LOG_FILE = "server_debug.log"

def log_to_file(message: str):
    """Directly append to a debug file to bypass stdout buffering issues."""
    try:
        # Write to file in the root directory (where main.py is likely running)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            timestamp = datetime.now().isoformat()
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass
