"""Saved dashboard launcher settings."""

from __future__ import annotations

import json
import shlex
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path


BACKENDS = ["picamera2", "mock", "opencv", "auto"]
ROTATIONS = [0, 90, 180, 270]
FPS_VALUES = [2.0, 5.0, 10.0, 15.0, 20.0]
CONFIDENCE_VALUES = [0.25, 0.40, 0.50, 0.60, 0.70, 0.80]
INFERENCE_SIZE_VALUES = [160, 224, 320, 416, 512, 640]
DETECT_EVERY_VALUES = [1, 2, 3, 5, 10]
LOG_EVERY_VALUES = [1, 5, 10, 30, 60]
DEFAULT_CONFIG_PATH = Path("config/dashboard_tui.json")


@dataclass
class DashboardSettings:
    backend: str = "picamera2"
    host: str = "0.0.0.0"
    port: int = 8765
    width: int = 640
    height: int = 480
    device: int = 0
    model: str = "yolo11n.pt"
    confidence: float = 0.60
    inference_size: int = 640
    mock_detector: bool = False
    flip_horizontal: bool = False
    flip_vertical: bool = False
    rotate: int = 0
    target_fps: float = 10.0
    detect_every_frames: int = 1
    log_detections: bool = False
    write_log_file: bool = False
    log_file: str = "artifacts/detections.jsonl"
    log_every_frames: int = 1


def load_settings(path: Path = DEFAULT_CONFIG_PATH) -> DashboardSettings:
    """Load saved settings, falling back to defaults if the file is absent or invalid."""
    if not path.exists():
        return DashboardSettings()

    try:
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError):
        return DashboardSettings()

    valid_fields = {field.name for field in fields(DashboardSettings)}
    defaults = asdict(DashboardSettings())
    defaults.update({key: value for key, value in payload.items() if key in valid_fields})
    return DashboardSettings(**defaults)


def save_settings(settings: DashboardSettings, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Save settings as local JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(asdict(settings), file, indent=2)
        file.write("\n")


def build_dashboard_command(settings: DashboardSettings) -> list[str]:
    """Build the dashboard command from saved settings."""
    command = [
        sys.executable,
        "-m",
        "cv_module.gui",
        "--backend",
        settings.backend,
        "--host",
        settings.host,
        "--port",
        str(settings.port),
        "--device",
        str(settings.device),
        "--width",
        str(settings.width),
        "--height",
        str(settings.height),
        "--rotate",
        str(settings.rotate),
        "--model",
        settings.model,
        "--confidence",
        f"{settings.confidence:.2f}",
        "--inference-size",
        str(settings.inference_size),
        "--target-fps",
        f"{settings.target_fps:g}",
        "--detect-every-frames",
        str(settings.detect_every_frames),
    ]

    if settings.flip_horizontal:
        command.append("--flip-horizontal")
    if settings.flip_vertical:
        command.append("--flip-vertical")
    if settings.mock_detector:
        command.append("--mock-detector")
    if settings.log_detections:
        command.append("--log-detections")
    if settings.log_detections or settings.write_log_file:
        command.extend(["--log-every-frames", str(settings.log_every_frames)])
    if settings.write_log_file:
        command.extend(["--log-file", settings.log_file])

    return command


def format_command(command: list[str]) -> str:
    """Return a shell-friendly command string."""
    return " ".join(shlex.quote(part) for part in command)
