"""Browser dashboard for observing camera frames and detections."""

from __future__ import annotations

import argparse
import json
import signal
import threading
import time
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from cv_module.camera import CameraError, create_camera
from cv_module.config import load_config
from cv_module.detector import (
    Detection,
    DetectorError,
    MockDetector,
    YOLODetector,
    draw_detections,
)
from cv_module.state_machine import CVState


@dataclass(frozen=True)
class DashboardConfig:
    host: str
    port: int
    camera_backend: str
    camera_device: int
    width: int
    height: int
    flip_horizontal: bool
    flip_vertical: bool
    rotate: int
    model: str
    confidence: float
    inference_size: int
    mock_detector: bool
    target_fps: float
    detect_every_frames: int
    log_detections: bool
    log_every_frames: int
    log_file: Path | None


class DetectionWorker:
    """Background camera/detector loop shared by HTTP handlers."""

    def __init__(self, config: DashboardConfig) -> None:
        self.config = config
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._camera = None
        self._latest_jpeg: bytes | None = None
        self._last_log_frame = 0
        self._status: dict[str, Any] = {
            "state": CVState.SEARCH.value,
            "running": False,
            "camera_backend": config.camera_backend,
            "transform": _transform_label(config.flip_horizontal, config.flip_vertical, config.rotate),
            "model": "mock" if config.mock_detector else config.model,
            "inference_size": config.inference_size,
            "detect_every_frames": config.detect_every_frames,
            "frame_id": 0,
            "source": None,
            "fps": 0.0,
            "timing_ms": {},
            "detections_fresh": False,
            "detections": [],
            "error": None,
        }

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="cv-dashboard-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._camera is not None:
            self._camera.close()

    def get_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._status)

    def _run(self) -> None:
        frame_interval = 1.0 / max(1.0, self.config.target_fps)
        detector = self._create_detector()
        if detector is None:
            return

        try:
            self._camera = create_camera(
                backend=self.config.camera_backend,
                device=self.config.camera_device,
                width=self.config.width,
                height=self.config.height,
                flip_horizontal=self.config.flip_horizontal,
                flip_vertical=self.config.flip_vertical,
                rotate=self.config.rotate,
            )
            self._camera.start()
        except CameraError as exc:
            self._set_error(str(exc))
            return

        self._update_status(running=True, error=None)
        previous_time = time.perf_counter()
        last_detections: list[Detection] = []

        while not self._stop.is_set():
            loop_started = time.perf_counter()
            try:
                capture_started = time.perf_counter()
                frame = self._camera.read()
                capture_ms = (time.perf_counter() - capture_started) * 1000.0

                detect_started = time.perf_counter()
                should_detect = (
                    not last_detections
                    or self.config.detect_every_frames <= 1
                    or (frame.frame_id - 1) % self.config.detect_every_frames == 0
                )
                if should_detect:
                    detections = detector.detect(frame.image)
                    last_detections = detections
                else:
                    detections = last_detections
                detect_ms = (time.perf_counter() - detect_started) * 1000.0

                draw_started = time.perf_counter()
                overlay = draw_detections(frame.image, detections)
                draw_ms = (time.perf_counter() - draw_started) * 1000.0

                encode_started = time.perf_counter()
                jpeg = _encode_jpeg(overlay)
                encode_ms = (time.perf_counter() - encode_started) * 1000.0

                now = time.perf_counter()
                elapsed = max(0.0001, now - previous_time)
                previous_time = now
                fps = 1.0 / elapsed
                loop_ms = (now - loop_started) * 1000.0

                self._update_frame(
                    jpeg=jpeg,
                    frame_id=frame.frame_id,
                    source=frame.source,
                    fps=fps,
                    timing_ms={
                        "capture": round(capture_ms, 1),
                        "detect": round(detect_ms, 1),
                        "draw": round(draw_ms, 1),
                        "encode": round(encode_ms, 1),
                        "loop": round(loop_ms, 1),
                    },
                    detections_fresh=should_detect,
                    detections=detections,
                )
            except (CameraError, DetectorError, RuntimeError) as exc:
                self._set_error(str(exc))
                time.sleep(0.25)

            sleep_for = frame_interval - (time.perf_counter() - loop_started)
            if sleep_for > 0:
                time.sleep(sleep_for)

        self._update_status(running=False)

    def _create_detector(self) -> MockDetector | YOLODetector | None:
        if self.config.mock_detector:
            return MockDetector()

        try:
            return YOLODetector(
                self.config.model,
                self.config.confidence,
                image_size=self.config.inference_size,
            )
        except DetectorError as exc:
            self._set_error(str(exc))
            return None

    def _update_frame(
        self,
        jpeg: bytes,
        frame_id: int,
        source: str,
        fps: float,
        timing_ms: dict[str, float],
        detections_fresh: bool,
        detections: list[Detection],
    ) -> None:
        with self._lock:
            self._latest_jpeg = jpeg
            self._status.update(
                {
                    "running": True,
                    "state": CVState.SEARCH.value,
                    "frame_id": frame_id,
                    "source": source,
                    "fps": round(fps, 1),
                    "timing_ms": timing_ms,
                    "detections_fresh": detections_fresh,
                    "detections": [_detection_to_dict(detection) for detection in detections],
                    "error": None,
                }
            )
        self._log_frame(frame_id, source, fps, timing_ms, detections)

    def _update_status(self, **values: Any) -> None:
        with self._lock:
            self._status.update(values)

    def _set_error(self, message: str) -> None:
        self._update_status(running=False, error=message)

    def _log_frame(
        self,
        frame_id: int,
        source: str,
        fps: float,
        timing_ms: dict[str, float],
        detections: list[Detection],
    ) -> None:
        if not self.config.log_detections and self.config.log_file is None:
            return

        every = max(1, self.config.log_every_frames)
        if frame_id - self._last_log_frame < every:
            return

        self._last_log_frame = frame_id
        timestamp = time.time()
        rows = [
            {
                "timestamp": round(timestamp, 3),
                "frame_id": frame_id,
                "source": source,
                "fps": round(fps, 1),
                "class_id": detection.class_id,
                "class_name": detection.class_name,
                "confidence": round(detection.confidence, 3),
                "bbox_xyxy": [round(value, 1) for value in detection.bbox_xyxy],
                "bbox_area": round(detection.bbox_area, 1),
                "inference_ms": round(detection.inference_ms, 1),
                "capture_ms": timing_ms["capture"],
                "detect_ms": timing_ms["detect"],
                "draw_ms": timing_ms["draw"],
                "encode_ms": timing_ms["encode"],
                "loop_ms": timing_ms["loop"],
            }
            for detection in detections
        ]

        if self.config.log_detections:
            if rows:
                for row in rows:
                    print(
                        "detected frame_id={frame_id} class={class_name} conf={confidence:.3f} "
                        "bbox={bbox_xyxy} inference_ms={inference_ms:.1f} fps={fps:.1f} "
                        "capture_ms={capture_ms:.1f} detect_ms={detect_ms:.1f} encode_ms={encode_ms:.1f}".format(
                            **row
                        ),
                        flush=True,
                    )
            else:
                print(
                    "detected frame_id={frame_id} detections=0 fps={fps:.1f} "
                    "capture_ms={capture} detect_ms={detect} encode_ms={encode}".format(
                        frame_id=frame_id,
                        fps=fps,
                        capture=timing_ms["capture"],
                        detect=timing_ms["detect"],
                        encode=timing_ms["encode"],
                    ),
                    flush=True,
                )

        if self.config.log_file is not None:
            self.config.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.config.log_file.open("a", encoding="utf-8") as file:
                if rows:
                    for row in rows:
                        file.write(json.dumps(row) + "\n")
                else:
                    file.write(
                        json.dumps(
                            {
                                "timestamp": round(timestamp, 3),
                                "frame_id": frame_id,
                                "source": source,
                                "fps": round(fps, 1),
                                "detections": 0,
                                "capture_ms": timing_ms["capture"],
                                "detect_ms": timing_ms["detect"],
                                "draw_ms": timing_ms["draw"],
                                "encode_ms": timing_ms["encode"],
                                "loop_ms": timing_ms["loop"],
                            }
                        )
                        + "\n"
                    )


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], worker: DetectionWorker) -> None:
        super().__init__(server_address, DashboardHandler)
        self.worker = worker


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/?"):
            self._send_html()
            return
        if self.path == "/status":
            self._send_json(self.server.worker.get_status())
            return
        if self.path == "/snapshot.jpg":
            self._send_snapshot()
            return
        if self.path == "/stream.mjpg":
            self._send_stream()
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_html(self) -> None:
        html = _dashboard_html().encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def _send_json(self, payload: dict[str, Any]) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_snapshot(self) -> None:
        jpeg = self.server.worker.get_jpeg()
        if jpeg is None:
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "No frame available yet")
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(jpeg)))
        self.end_headers()
        self.wfile.write(jpeg)

    def _send_stream(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        while True:
            jpeg = self.server.worker.get_jpeg()
            if jpeg is None:
                time.sleep(0.1)
                continue

            try:
                self.wfile.write(b"--frame\r\n")
                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii"))
                self.wfile.write(jpeg)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                break

            time.sleep(0.05)


def main() -> int:
    config = load_config()
    parser = argparse.ArgumentParser(description="Run the CV browser dashboard.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--backend",
        default=config.camera_backend,
        choices=["auto", "mock", "picamera2", "opencv"],
    )
    parser.add_argument("--device", type=int, default=config.camera_device)
    parser.add_argument("--width", type=int, default=config.frame_width)
    parser.add_argument("--height", type=int, default=config.frame_height)
    parser.add_argument("--flip-horizontal", action="store_true", default=config.flip_horizontal)
    parser.add_argument("--flip-vertical", action="store_true", default=config.flip_vertical)
    parser.add_argument("--rotate", type=int, default=config.rotate, choices=[0, 90, 180, 270])
    parser.add_argument("--model", default=config.yolo_model)
    parser.add_argument("--confidence", type=float, default=config.detect_confidence)
    parser.add_argument("--inference-size", type=int, default=config.inference_size)
    parser.add_argument("--mock-detector", action="store_true")
    parser.add_argument("--target-fps", type=float, default=10.0)
    parser.add_argument("--detect-every-frames", type=int, default=config.detect_every_frames)
    parser.add_argument("--log-detections", action="store_true")
    parser.add_argument("--log-every-frames", type=int, default=1)
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args()

    dashboard_config = DashboardConfig(
        host=args.host,
        port=args.port,
        camera_backend=args.backend,
        camera_device=args.device,
        width=args.width,
        height=args.height,
        flip_horizontal=args.flip_horizontal,
        flip_vertical=args.flip_vertical,
        rotate=args.rotate,
        model=args.model,
        confidence=args.confidence,
        inference_size=args.inference_size,
        mock_detector=args.mock_detector,
        target_fps=args.target_fps,
        detect_every_frames=max(1, args.detect_every_frames),
        log_detections=args.log_detections,
        log_every_frames=args.log_every_frames,
        log_file=args.log_file,
    )

    worker = DetectionWorker(dashboard_config)
    worker.start()
    server = DashboardServer((args.host, args.port), worker)

    def request_stop(_signum: int, _frame: object) -> None:
        threading.Thread(target=server.shutdown, name="cv-dashboard-shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    print(f"CV dashboard running at http://{args.host}:{args.port}")
    print(f"camera={args.backend} detector={'mock' if args.mock_detector else args.model}")
    print(f"camera_transform={_transform_label(args.flip_horizontal, args.flip_vertical, args.rotate)}")
    print(f"inference_size={args.inference_size} detect_every_frames={max(1, args.detect_every_frames)}")
    if args.log_detections:
        print(f"detection logging enabled every {max(1, args.log_every_frames)} frame(s)")
    if args.log_file:
        print(f"detection log file: {args.log_file}")

    try:
        server.serve_forever()
    finally:
        worker.stop()
        server.server_close()

    return 0


def _encode_jpeg(frame_rgb: Any) -> bytes:
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("Dashboard streaming requires the 'opencv-python' package") from exc

    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    ok, encoded = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok:
        raise RuntimeError("Could not encode JPEG frame")
    return encoded.tobytes()


def _detection_to_dict(detection: Detection) -> dict[str, Any]:
    data = asdict(detection)
    data["bbox_xyxy"] = [round(value, 1) for value in detection.bbox_xyxy]
    data["confidence"] = round(detection.confidence, 3)
    data["inference_ms"] = round(detection.inference_ms, 1)
    data["bbox_area"] = round(detection.bbox_area, 1)
    return data


def _transform_label(flip_horizontal: bool, flip_vertical: bool, rotate: int) -> str:
    transforms: list[str] = []
    if rotate:
        transforms.append(f"rotate{rotate}")
    if flip_horizontal:
        transforms.append("flip_horizontal")
    if flip_vertical:
        transforms.append("flip_vertical")
    return "+".join(transforms) if transforms else "none"


def _dashboard_html() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CV Dashboard</title>
  <style>
    :root {
      color-scheme: dark;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #111317;
      color: #edf0f2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: #111317;
    }
    main {
      min-height: 100vh;
      display: grid;
      grid-template-columns: minmax(0, 1fr) 320px;
    }
    .video {
      display: grid;
      place-items: center;
      min-width: 0;
      padding: 16px;
      background: #08090b;
    }
    .video img {
      display: block;
      width: 100%;
      max-height: calc(100vh - 32px);
      object-fit: contain;
      border: 1px solid #2a313a;
      background: #050607;
    }
    aside {
      border-left: 1px solid #2a313a;
      background: #171b20;
      padding: 16px;
      overflow: auto;
    }
    h1 {
      margin: 0 0 16px;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0;
    }
    h2 {
      margin: 22px 0 10px;
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .08em;
      color: #9fb0be;
    }
    dl {
      display: grid;
      grid-template-columns: 112px minmax(0, 1fr);
      gap: 8px 12px;
      margin: 0;
      font-size: 14px;
    }
    dt { color: #9fb0be; }
    dd {
      margin: 0;
      color: #f5f7f8;
      overflow-wrap: anywhere;
    }
    .status {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 6px 9px;
      border: 1px solid #2a313a;
      border-radius: 6px;
      background: #111317;
      font-size: 13px;
      color: #dfe6eb;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: #e05f5f;
    }
    .status[data-running="true"] .dot { background: #45c16f; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }
    th, td {
      padding: 8px 0;
      border-bottom: 1px solid #2a313a;
      text-align: left;
      vertical-align: top;
    }
    th {
      color: #9fb0be;
      font-weight: 600;
    }
    td { color: #f5f7f8; }
    .error {
      margin-top: 14px;
      color: #ffb4a8;
      font-size: 13px;
      line-height: 1.4;
      overflow-wrap: anywhere;
    }
    @media (max-width: 860px) {
      main { grid-template-columns: 1fr; }
      aside {
        border-left: 0;
        border-top: 1px solid #2a313a;
      }
      .video { padding: 8px; }
      .video img { max-height: 62vh; }
    }
  </style>
</head>
<body>
  <main>
    <section class="video">
      <img src="/stream.mjpg" alt="Live camera stream with detection overlay">
    </section>
    <aside>
      <h1>CV Dashboard</h1>
      <div class="status" id="status-pill" data-running="false">
        <span class="dot"></span>
        <span id="running">Starting</span>
      </div>
      <h2>State</h2>
      <dl>
        <dt>CV</dt><dd id="state">-</dd>
        <dt>Frame</dt><dd id="frame">-</dd>
        <dt>Source</dt><dd id="source">-</dd>
        <dt>FPS</dt><dd id="fps">-</dd>
        <dt>Model</dt><dd id="model">-</dd>
        <dt>Inference</dt><dd id="inference">-</dd>
        <dt>Detect Every</dt><dd id="detect-every">-</dd>
        <dt>Transform</dt><dd id="transform">-</dd>
        <dt>Timing</dt><dd id="timing">-</dd>
      </dl>
      <h2>Detections</h2>
      <table>
        <thead>
          <tr><th>Class</th><th>Conf</th><th>Box</th></tr>
        </thead>
        <tbody id="detections">
          <tr><td colspan="3">-</td></tr>
        </tbody>
      </table>
      <div class="error" id="error"></div>
    </aside>
  </main>
  <script>
    const setText = (id, value) => {
      document.getElementById(id).textContent = value ?? "-";
    };

    async function refreshStatus() {
      try {
        const response = await fetch("/status", { cache: "no-store" });
        const data = await response.json();
        const running = Boolean(data.running);
        document.getElementById("status-pill").dataset.running = String(running);
        setText("running", running ? "Running" : "Stopped");
        setText("state", data.state);
        setText("frame", data.frame_id);
        setText("source", data.source);
        setText("fps", data.fps);
        setText("model", data.model);
        setText("inference", data.inference_size);
        setText("detect-every", data.detect_every_frames);
        setText("transform", data.transform);
        const timing = data.timing_ms || {};
        setText("timing", `cap ${timing.capture ?? "-"} / det ${timing.detect ?? "-"} / draw ${timing.draw ?? "-"} / enc ${timing.encode ?? "-"} ms`);
        document.getElementById("error").textContent = data.error || "";

        const body = document.getElementById("detections");
        body.innerHTML = "";
        const detections = data.detections || [];
        if (detections.length === 0) {
          body.innerHTML = '<tr><td colspan="3">None</td></tr>';
          return;
        }
        for (const detection of detections) {
          const row = document.createElement("tr");
          row.innerHTML = `<td>${detection.class_name}</td><td>${detection.confidence}</td><td>${detection.bbox_xyxy.join(", ")}</td>`;
          body.appendChild(row);
        }
      } catch (error) {
        document.getElementById("status-pill").dataset.running = "false";
        setText("running", "Disconnected");
      }
    }

    refreshStatus();
    setInterval(refreshStatus, 500);
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())
