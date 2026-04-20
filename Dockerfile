# ============================================================
# Smart City Traffic Monitor — Dockerfile
# Multi-stage build for React frontend + FastAPI backend
# ============================================================

# ── Stage 1: Build Frontend (Node) ─────────────────────────────
FROM node:20-slim AS frontend-builder
WORKDIR /build

# Copy explicitly to take advantage of caching
COPY frontend/package*.json ./
RUN npm install

# Build the Vite project
COPY frontend/ ./
RUN npm run build

# ── Stage 2: Backend (Python) ──────────────────────────────────
FROM python:3.12-slim

# Prevent .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# ── System dependencies
# OpenCV, FFmpeg, YOLO, EasyOCR, Tesseract, and ODBC driver for SQL Server
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    gnupg2 \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    unixodbc \
    unixodbc-dev \
    tesseract-ocr \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# ── Microsoft ODBC Driver 17 for SQL Server
RUN curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
       > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql17 \
    && rm -rf /var/lib/apt/lists/*

# ── Application setup
WORKDIR /app

# Copy requirements first (better Docker layer caching)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy backend files
COPY backend/ backend/

# Copy the built React app from Stage 1
COPY --from=frontend-builder /build/dist /app/frontend/dist

# Create necessary directories inside backend
RUN mkdir -p backend/data/videos backend/data/outputs backend/logs backend/models

# ── Ports
# Both FastAPI and the static React build run on 8000
EXPOSE 8000

# ── Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# ── Default entrypoint: FastAPI ────────────────────────────────
CMD ["uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000"]