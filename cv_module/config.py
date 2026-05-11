"""Configuration defaults for the CV module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CVConfig:
    """Runtime configuration defaults."""

    log_level: str = "INFO"
    camera_backend: str = "auto"
    camera_device: int = 0
    frame_width: int = 640
    frame_height: int = 480
    flip_horizontal: bool = False
    flip_vertical: bool = False
    rotate: int = 0
    yolo_model: str = "yolo11n.pt"
    detect_confidence: float = 0.60
    inference_size: int = 640
    detect_every_frames: int = 1
    lock_avg_confidence: float = 0.70
    lock_confirm_frames: int = 10
    lost_frames_limit: int = 15


def load_config() -> CVConfig:
    """Load configuration.

    Phase 0 intentionally uses code defaults so the program runs without
    hardware, environment variables, or config files.
    """
    return CVConfig()
