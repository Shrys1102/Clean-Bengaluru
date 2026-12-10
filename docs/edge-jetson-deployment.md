# Clean Bengaluru — Edge AI Deployment Guide (NVIDIA Jetson / Bus Gateway)

> **Status:** Architecture & Configuration Documented (Not deployed on physical Jetson hardware in this repository).

## 1. Model Export (ONNX / TensorRT)

On a supported Linux/Jetson environment with `ultralytics` and PyTorch:

```bash
yolo export model=backend/models/yolov8s-garbage-detection.pt format=onnx imgsz=640 simplify=True
# On Jetson Orin / Xavier with TensorRT:
trtexec --onnx=yolov8s-garbage-detection.onnx --saveEngine=yolov8s-garbage-detection.engine --fp16
```

If TensorRT/CUDA is unavailable, `GarbageDetector` automatically falls back to CPU (`YOLO_DEVICE=cpu`).

## 2. Offline Buffering & HMAC Telemetry Protocol

1. Edge agent samples road-facing frames at `1.0s` intervals and runs local inference.
2. When cellular connectivity drops, observations + GPS fixes are buffered locally in SQLite/disk queue.
3. On reconnect, the edge agent signs requests using `X-Camera-Id`, `X-Camera-Timestamp`, `X-Camera-Nonce`, and `X-Camera-Signature` (HMAC-SHA256) against:
   - `POST /api/v1/cameras/{camera_id}/heartbeat`
   - `POST /api/v1/cameras/{camera_id}/telemetry`
   - `POST /api/v1/cameras/{camera_id}/ingest-frame`
