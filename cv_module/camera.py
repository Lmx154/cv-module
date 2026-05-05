"""Camera backends for Phase 1 vision testing."""

from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from typing import Protocol

import numpy as np


class CameraError(RuntimeError):
    """Raised when a camera backend cannot start or read frames."""


@dataclass(frozen=True)
class CameraFrame:
    """One RGB camera frame."""

    image: np.ndarray
    frame_id: int
    timestamp: float
    source: str


class Camera(Protocol):
    """Common camera interface."""

    def start(self) -> None:
        """Open the camera backend."""

    def read(self) -> CameraFrame:
        """Read one RGB frame."""

    def close(self) -> None:
        """Release camera resources."""


class MockCamera:
    """Synthetic camera used for no-hardware validation."""

    def __init__(self, width: int = 640, height: int = 480) -> None:
        self.width = width
        self.height = height
        self.frame_id = 0
        self.started = False

    def start(self) -> None:
        self.started = True

    def read(self) -> CameraFrame:
        if not self.started:
            raise CameraError("MockCamera.read() called before start()")

        self.frame_id += 1
        image = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        image[:, :] = (20, 24, 32)

        box_width = self.width // 5
        box_height = self.height // 4
        travel = max(1, self.width - box_width - 40)
        left = 20 + ((self.frame_id * 11) % travel)
        top = self.height // 2 - box_height // 2
        image[top : top + box_height, left : left + box_width] = (40, 180, 90)

        return CameraFrame(
            image=image,
            frame_id=self.frame_id,
            timestamp=monotonic(),
            source="mock",
        )

    def close(self) -> None:
        self.started = False


class OpenCVCamera:
    """OpenCV camera backend returning RGB frames."""

    def __init__(self, device: int = 0, width: int = 640, height: int = 480) -> None:
        self.device = device
        self.width = width
        self.height = height
        self.frame_id = 0
        self._cv2 = None
        self._capture = None

    def start(self) -> None:
        try:
            import cv2
        except ImportError as exc:
            raise CameraError("OpenCV backend requires the 'opencv-python' package") from exc

        capture = cv2.VideoCapture(self.device)
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        if not capture.isOpened():
            capture.release()
            raise CameraError(f"Could not open OpenCV camera device {self.device}")

        self._cv2 = cv2
        self._capture = capture

    def read(self) -> CameraFrame:
        if self._capture is None or self._cv2 is None:
            raise CameraError("OpenCVCamera.read() called before start()")

        ok, frame_bgr = self._capture.read()
        if not ok:
            raise CameraError("OpenCV camera read failed")

        self.frame_id += 1
        frame_rgb = self._cv2.cvtColor(frame_bgr, self._cv2.COLOR_BGR2RGB)
        return CameraFrame(
            image=frame_rgb,
            frame_id=self.frame_id,
            timestamp=monotonic(),
            source=f"opencv:{self.device}",
        )

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
        self._capture = None


class Picamera2Camera:
    """Picamera2 backend returning RGB frames."""

    def __init__(self, width: int = 640, height: int = 480) -> None:
        self.width = width
        self.height = height
        self.frame_id = 0
        self._camera = None

    def start(self) -> None:
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise CameraError("Picamera2 backend requires the 'picamera2' package") from exc

        try:
            camera_info = Picamera2.global_camera_info()
            if not camera_info:
                raise CameraError(
                    "Picamera2 found no camera devices. Check the ribbon cable, camera port, "
                    "and run 'rpicam-hello --list-cameras'."
                )

            camera = Picamera2()
            config = camera.create_preview_configuration(
                main={"format": "RGB888", "size": (self.width, self.height)}
            )
            camera.configure(config)
            camera.start()
        except CameraError:
            raise
        except Exception as exc:
            raise CameraError(f"Could not start Picamera2 camera: {exc}") from exc

        self._camera = camera

    def read(self) -> CameraFrame:
        if self._camera is None:
            raise CameraError("Picamera2Camera.read() called before start()")

        self.frame_id += 1
        frame_rgb = self._camera.capture_array()
        return CameraFrame(
            image=frame_rgb,
            frame_id=self.frame_id,
            timestamp=monotonic(),
            source="picamera2",
        )

    def close(self) -> None:
        if self._camera is not None:
            self._camera.stop()
        self._camera = None


def create_camera(
    backend: str = "auto",
    device: int = 0,
    width: int = 640,
    height: int = 480,
) -> Camera:
    """Create a camera backend without starting it."""
    if backend == "mock":
        return MockCamera(width=width, height=height)
    if backend == "opencv":
        return OpenCVCamera(device=device, width=width, height=height)
    if backend == "picamera2":
        return Picamera2Camera(width=width, height=height)
    if backend == "auto":
        try:
            import picamera2  # noqa: F401
        except ImportError:
            try:
                import cv2  # noqa: F401
            except ImportError:
                return MockCamera(width=width, height=height)
            return OpenCVCamera(device=device, width=width, height=height)
        return Picamera2Camera(width=width, height=height)

    raise CameraError(f"Unsupported camera backend: {backend}")
