#!/bin/bash

# Development server with auto-reload and detailed logging
echo "Starting SnapKid Backend in development mode with detailed logging..."
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug --access-log
