# CV Module

Incremental computer vision autonomy module for drone target detection, lock negotiation, and verification.

Start with Phase 0:

```bash
python main.py
```

Expected output:

```text
CV module started
State: SEARCH
No camera/detector initialized yet
```

See [CV_AUTONOMY_PLAN.md](CV_AUTONOMY_PLAN.md) for the full phased plan.

## Phase 1 Vision Checks

No-hardware validation:

```bash
python -m cv_module.tools.test_camera --backend mock --frames 3
python -m cv_module.tools.test_detector --mock-detector --backend mock --frames 3
```

Raspberry Pi camera check:

```bash
python -m cv_module.tools.test_camera --backend picamera2 --frames 30
```

YOLO camera check:

```bash
python -m cv_module.tools.test_detector --backend picamera2 --model yolo11n.pt --frames 30
```

## Browser Dashboard

No-hardware dashboard:

```bash
uv run cv-dashboard --backend mock --mock-detector
```

Pi camera + YOLO dashboard:

```bash
uv run cv-dashboard --backend picamera2 --model yolo11n.pt --host 0.0.0.0
```

Open `http://127.0.0.1:8765` on the Pi, or use the Pi's network address when binding to `0.0.0.0`.
