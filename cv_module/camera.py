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


class TransformedCamera:
    """Camera wrapper that transforms frames before downstream processing."""

    def __init__(
        self,
        camera: Camera,
        flip_horizontal: bool = False,
        flip_vertical: bool = False,
        rotate: int = 0,
    ) -> None:
        if rotate not in {0, 90, 180, 270}:
            raise CameraError("rotate must be one of: 0, 90, 180, 270")

        self.camera = camera
        self.flip_horizontal = flip_horizontal
        self.flip_vertical = flip_vertical
        self.rotate = rotate

    def start(self) -> None:
        self.camera.start()

    def read(self) -> CameraFrame:
        frame = self.camera.read()
        image = transform_image(
            frame.image,
            flip_horizontal=self.flip_horizontal,
            flip_vertical=self.flip_vertical,
            rotate=self.rotate,
        )
        return CameraFrame(
            image=image,
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
            source=_transformed_source(
                frame.source,
                flip_horizontal=self.flip_horizontal,
                flip_vertical=self.flip_vertical,
                rotate=self.rotate,
            ),
        )

    def close(self) -> None:
        self.camera.close()


def transform_image(
    image: np.ndarray,
    flip_horizontal: bool = False,
    flip_vertical: bool = False,
    rotate: int = 0,
) -> np.ndarray:
    """Transform an RGB frame before detection and display."""
    transformed = image

    if rotate == 90:
        transformed = np.rot90(transformed, k=3)
    elif rotate == 180:
        transformed = np.rot90(transformed, k=2)
    elif rotate == 270:
        transformed = np.rot90(transformed, k=1)
    elif rotate != 0:
        raise CameraError("rotate must be one of: 0, 90, 180, 270")

    if flip_horizontal:
        transformed = np.flip(transformed, axis=1)
    if flip_vertical:
        transformed = np.flip(transformed, axis=0)

    return np.ascontiguousarray(transformed)


def create_camera(
    backend: str = "auto",
    device: int = 0,
    width: int = 640,
    height: int = 480,
    flip_horizontal: bool = False,
    flip_vertical: bool = False,
    rotate: int = 0,
) -> Camera:
    """Create a camera backend without starting it."""
    if backend == "mock":
        camera: Camera = MockCamera(width=width, height=height)
    elif backend == "opencv":
        camera = OpenCVCamera(device=device, width=width, height=height)
    elif backend == "picamera2":
        camera = Picamera2Camera(width=width, height=height)
    elif backend == "auto":
        try:
            import picamera2  # noqa: F401
        except ImportError:
            try:
                import cv2  # noqa: F401
            except ImportError:
                camera = MockCamera(width=width, height=height)
            else:
                camera = OpenCVCamera(device=device, width=width, height=height)
        else:
            camera = Picamera2Camera(width=width, height=height)
    else:
        raise CameraError(f"Unsupported camera backend: {backend}")

    if flip_horizontal or flip_vertical or rotate:
        return TransformedCamera(
            camera,
            flip_horizontal=flip_horizontal,
            flip_vertical=flip_vertical,
            rotate=rotate,
        )

    return camera


def _transformed_source(
    source: str,
    flip_horizontal: bool,
    flip_vertical: bool,
    rotate: int,
) -> str:
    transforms: list[str] = []
    if rotate:
        transforms.append(f"rotate{rotate}")
    if flip_horizontal:
        transforms.append("flip_h")
    if flip_vertical:
        transforms.append("flip_v")

    if not transforms:
        return source

    return f"{source}+{'+'.join(transforms)}"
