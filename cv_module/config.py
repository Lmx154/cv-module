"""Configuration defaults for the CV module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CVConfig:
    """Runtime configuration for Phase 0 startup."""

    log_level: str = "INFO"
    detect_confidence: float = 0.60
    lock_avg_confidence: float = 0.70
    lock_confirm_frames: int = 10
    lost_frames_limit: int = 15


def load_config() -> CVConfig:
    """Load configuration.

    Phase 0 intentionally uses code defaults so the program runs without
    hardware, environment variables, or config files.
    """
    return CVConfig()
