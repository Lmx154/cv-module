# CV Module

Computer vision module for incremental drone autonomy development.

The main entry point is the terminal launcher:

```bash
uv run cv-tui
```

Use the TUI to choose the camera backend, orientation, detector mode, FPS/performance settings, and logging. Press `Enter` to launch the browser dashboard.

The launcher saves your selections to:

```text
config/dashboard_tui.json
```

Next time you run `uv run cv-tui`, those choices are loaded automatically.

## Quick Start

Install/sync dependencies:

```bash
uv sync --python /usr/bin/python
```

Download and validate the YOLO model:

```bash
uv run python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"
```

Check the Pi camera:

```bash
rpicam-hello --list-cameras
rpicam-hello --timeout 5000
```

Launch the app:

```bash
uv run cv-tui
```

Open the dashboard:

```text
http://127.0.0.1:8765
```

If the TUI host is set to `0.0.0.0`, open the Pi from another machine with:

```text
http://<pi-ip-address>:8765
```

## TUI Controls

Common settings:

```text
Camera backend       picamera2, mock, opencv, auto
Rotate               0, 90, 180, 270
Flip horizontal      fixes left/right mirror
Flip vertical        fixes vertical inversion
Detector             YOLO or mock
Inference size       lower this first if FPS is low
Detect every frames  run YOLO less often while keeping live video updating
Terminal logging     print detections to the terminal
Write JSONL log      save detection records to artifacts/detections.jsonl
```

Navigation:

```text
Up/Down              select setting
Left/Right or Space  change setting
E                    edit text/number fields
Enter                save config and launch dashboard
Q                    quit
```

Reset saved choices:

```bash
uv run cv-tui --reset-config
```

Preview the saved launch command:

```bash
uv run cv-tui --print-command
```

## Performance Notes

If FPS is low, check the dashboard timing row:

```text
cap   camera capture time
det   YOLO inference time
draw  overlay drawing time
enc   JPEG stream encoding time
```

If `det` is high, lower `Inference size` in the TUI. Camera resolution alone may not help much because YOLO resizes frames internally.

Suggested starting points:

```text
Balanced:  Inference size 320, Detect every frames 1
Faster:    Inference size 224, Detect every frames 2
Debug UI:  Detector mock, Camera backend mock
```

## Direct Commands

The TUI is preferred, but direct commands are still useful for testing.

No-hardware dashboard:

```bash
uv run cv-dashboard --backend mock --mock-detector
```

Pi camera + YOLO dashboard:

```bash
uv run cv-dashboard --backend picamera2 --model yolo11n.pt --host 0.0.0.0
```

Pi camera + YOLO with logging:

```bash
uv run cv-dashboard --backend picamera2 --model yolo11n.pt --host 0.0.0.0 --log-detections --log-file artifacts/detections.jsonl
```

Camera test:

```bash
uv run python -m cv_module.tools.test_camera --backend picamera2 --frames 30
```

Detector test:

```bash
uv run python -m cv_module.tools.test_detector --backend picamera2 --model yolo11n.pt --frames 30
```

## Troubleshooting

If the dashboard says no camera is available, validate outside Python:

```bash
rpicam-hello --list-cameras
```

If that command shows no cameras, troubleshoot the physical connection first:

```text
Power down the Pi.
Reseat the ribbon cable on both ends.
Check cable orientation.
Make sure the camera is in the CSI camera port.
Boot and run rpicam-hello again.
```

If port `8765` is busy, choose another port in the TUI or run:

```bash
uv run cv-dashboard --backend picamera2 --model yolo11n.pt --host 0.0.0.0 --port 8766
```

## Project Plan

See [CV_AUTONOMY_PLAN.md](CV_AUTONOMY_PLAN.md) for the full incremental autonomy plan.

Current rule:

```text
No drone motion from CV commands until detection, state transitions, UART, and failsafes are proven.
```
