# Clean Bengaluru - Production Backend Dockerfile
# Multi-stage CPU-optimized build for FastAPI & YOLOv8 Computer Vision Pipeline

FROM python:3.11-slim AS runtime

# System environment configuration
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    YOLO_MODEL_PATH=/app/backend/models/yolov8s-garbage-detection.pt \
    SCENE_VALIDATOR_PATH=/app/backend/models/yolov8n.pt \
    UPLOAD_DIR=/app/storage/uploads \
    PORT=8000

# Install runtime system dependencies for OpenCV headless, FFmpeg video processing, PyTorch CPU OpenMP, and healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgomp1 \
    ffmpeg \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create secure non-root user and group
RUN addgroup --system --gid 10001 appgroup && \
    adduser --system --uid 10001 --ingroup appgroup --home /app appuser

WORKDIR /app

# Copy dependency manifest
COPY backend/requirements.txt /app/requirements.txt

# Install PyTorch CPU wheels first to ensure lean CPU container without unnecessary multi-GB CUDA wheels,
# then install remaining backend production dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r /app/requirements.txt

# Copy application source, models, and database migration scripts
COPY backend/app /app/backend/app
COPY backend/models /app/backend/models
COPY backend/scripts /app/backend/scripts
COPY database /app/database

# Create persistent storage directories with non-root ownership
RUN mkdir -p /app/storage/uploads && \
    chown -R appuser:appgroup /app

# Switch to non-root execution
USER appuser

EXPOSE 8000

# Container healthcheck querying API readiness (checks DB connectivity and AI model readiness)
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -f http://127.0.0.1:8000/ready || exit 1

CMD ["uvicorn", "app.main:app", "--app-dir", "/app/backend", "--host", "0.0.0.0", "--port", "8000"]
