"""YOLO detector and drawing helpers for Phase 1 testing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Protocol

import numpy as np


class DetectorError(RuntimeError):
    """Raised when the detector cannot load or run."""


@dataclass(frozen=True)
class Detection:
    """One object detection in image coordinates."""

    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float]
    inference_ms: float

    @property
    def bbox_area(self) -> float:
        x1, y1, x2, y2 = self.bbox_xyxy
        return max(0.0, x2 - x1) * max(0.0, y2 - y1)


class Detector(Protocol):
    """Common detector interface."""

    def detect(self, frame_rgb: np.ndarray) -> list[Detection]:
        """Return detections for one RGB frame."""


class MockDetector:
    """Synthetic detector used for no-network/no-model validation."""

    def detect(self, frame_rgb: np.ndarray) -> list[Detection]:
        height, width = frame_rgb.shape[:2]
        box_width = width * 0.22
        box_height = height * 0.28
        x1 = width * 0.39
        y1 = height * 0.36
        return [
            Detection(
                class_id=0,
                class_name="mock_target",
                confidence=0.91,
                bbox_xyxy=(x1, y1, x1 + box_width, y1 + box_height),
                inference_ms=0.0,
            )
        ]


class YOLODetector:
    """Ultralytics YOLO detector."""

    def __init__(
        self,
        model_path: str = "yolo11n.pt",
        confidence: float = 0.60,
        image_size: int = 640,
    ) -> None:
        self.model_path = model_path
        self.confidence = confidence
        self.image_size = image_size

        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise DetectorError("YOLODetector requires the 'ultralytics' package") from exc

        self._model = YOLO(model_path)

    def detect(self, frame_rgb: np.ndarray) -> list[Detection]:
        start = perf_counter()
        results = self._model.predict(
            frame_rgb,
            conf=self.confidence,
            imgsz=self.image_size,
            verbose=False,
        )
        elapsed_ms = (perf_counter() - start) * 1000.0

        detections: list[Detection] = []
        for result in results:
            names = result.names or {}
            if result.boxes is None:
                continue

            for box in result.boxes:
                class_id = int(box.cls.item())
                confidence = float(box.conf.item())
                xyxy = tuple(float(value) for value in box.xyxy[0].tolist())
                detections.append(
                    Detection(
                        class_id=class_id,
                        class_name=str(names.get(class_id, class_id)),
                        confidence=confidence,
                        bbox_xyxy=xyxy,
                        inference_ms=elapsed_ms,
                    )
                )

        return detections


def draw_detections(frame_rgb: np.ndarray, detections: list[Detection]) -> np.ndarray:
    """Return a copy of a frame with detection overlays."""
    output = frame_rgb.copy()

    try:
        import cv2
    except ImportError:
        return _draw_boxes_numpy(output, detections)

    for detection in detections:
        x1, y1, x2, y2 = (int(value) for value in detection.bbox_xyxy)
        label = f"{detection.class_name} {detection.confidence:.2f}"

        cv2.rectangle(output, (x1, y1), (x2, y2), (40, 220, 90), 2)
        cv2.circle(output, ((x1 + x2) // 2, (y1 + y2) // 2), 4, (255, 80, 80), -1)
        cv2.putText(
            output,
            label,
            (x1, max(16, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (40, 220, 90),
            1,
            cv2.LINE_AA,
        )

    height, width = output.shape[:2]
    cv2.line(output, (width // 2, 0), (width // 2, height), (90, 140, 255), 1)
    cv2.line(output, (0, height // 2), (width, height // 2), (90, 140, 255), 1)
    return output


def save_frame(path: Path, frame_rgb: np.ndarray) -> Path:
    """Save an RGB frame to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        import cv2
    except ImportError:
        ppm_path = path.with_suffix(".ppm")
        height, width = frame_rgb.shape[:2]
        with ppm_path.open("wb") as file:
            file.write(f"P6\n{width} {height}\n255\n".encode("ascii"))
            file.write(frame_rgb.astype(np.uint8).tobytes())
        return ppm_path

    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(path), frame_bgr)
    return path


def load_image_rgb(path: Path) -> np.ndarray:
    """Load an image as RGB using OpenCV."""
    try:
        import cv2
    except ImportError as exc:
        raise DetectorError("Loading image files requires the 'opencv-python' package") from exc

    image_bgr = cv2.imread(str(path))
    if image_bgr is None:
        raise DetectorError(f"Could not load image: {path}")
    return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)


def _draw_boxes_numpy(frame_rgb: np.ndarray, detections: list[Detection]) -> np.ndarray:
    """Draw simple boxes without OpenCV."""
    height, width = frame_rgb.shape[:2]
    for detection in detections:
        x1, y1, x2, y2 = (int(value) for value in detection.bbox_xyxy)
        x1 = min(max(0, x1), width - 1)
        x2 = min(max(0, x2), width - 1)
        y1 = min(max(0, y1), height - 1)
        y2 = min(max(0, y2), height - 1)
        frame_rgb[y1 : y1 + 2, x1:x2] = (40, 220, 90)
        frame_rgb[y2 - 2 : y2, x1:x2] = (40, 220, 90)
        frame_rgb[y1:y2, x1 : x1 + 2] = (40, 220, 90)
        frame_rgb[y1:y2, x2 - 2 : x2] = (40, 220, 90)

    frame_rgb[:, width // 2 : width // 2 + 1] = (90, 140, 255)
    frame_rgb[height // 2 : height // 2 + 1, :] = (90, 140, 255)
    return frame_rgb
