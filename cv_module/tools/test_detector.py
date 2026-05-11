"""Run YOLO detections on images or camera frames."""

from __future__ import annotations

import argparse
from pathlib import Path

from cv_module.camera import CameraError, create_camera
from cv_module.config import load_config
from cv_module.detector import (
    DetectorError,
    MockDetector,
    YOLODetector,
    draw_detections,
    load_image_rgb,
    save_frame,
)


def main() -> int:
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=config.yolo_model)
    parser.add_argument("--confidence", type=float, default=config.detect_confidence)
    parser.add_argument("--inference-size", type=int, default=config.inference_size)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--backend", default="mock", choices=["auto", "mock", "picamera2", "opencv"])
    parser.add_argument("--device", type=int, default=config.camera_device)
    parser.add_argument("--width", type=int, default=config.frame_width)
    parser.add_argument("--height", type=int, default=config.frame_height)
    parser.add_argument("--flip-horizontal", action="store_true", default=config.flip_horizontal)
    parser.add_argument("--flip-vertical", action="store_true", default=config.flip_vertical)
    parser.add_argument("--rotate", type=int, default=config.rotate, choices=[0, 90, 180, 270])
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--mock-detector", action="store_true")
    parser.add_argument("--save-dir", type=Path, default=Path("artifacts/detector"))
    parser.add_argument("--display", action="store_true")
    args = parser.parse_args()

    try:
        detector = (
            MockDetector()
            if args.mock_detector
            else YOLODetector(args.model, args.confidence, image_size=args.inference_size)
        )

        if args.image:
            frame_rgb = load_image_rgb(args.image)
            _run_frame(detector, frame_rgb, 1, args.save_dir, args.display)
            return 0

        camera = create_camera(
            backend=args.backend,
            device=args.device,
            width=args.width,
            height=args.height,
            flip_horizontal=args.flip_horizontal,
            flip_vertical=args.flip_vertical,
            rotate=args.rotate,
        )
        try:
            camera.start()
            for _ in range(args.frames):
                frame = camera.read()
                _run_frame(detector, frame.image, frame.frame_id, args.save_dir, args.display)
        finally:
            camera.close()

    except (CameraError, DetectorError) as exc:
        print(f"detector_error: {exc}")
        return 1

    return 0


def _run_frame(
    detector: object,
    frame_rgb: object,
    frame_id: int,
    save_dir: Path,
    display: bool,
) -> None:
    detections = detector.detect(frame_rgb)
    overlay = draw_detections(frame_rgb, detections)
    saved_path = save_frame(save_dir / f"detections_{frame_id:04d}.jpg", overlay)

    if detections:
        for detection in detections:
            print(
                "frame_id={frame_id} class={class_name} conf={confidence:.2f} "
                "bbox={bbox} inference_ms={inference_ms:.1f} saved={saved}".format(
                    frame_id=frame_id,
                    class_name=detection.class_name,
                    confidence=detection.confidence,
                    bbox=tuple(round(value, 1) for value in detection.bbox_xyxy),
                    inference_ms=detection.inference_ms,
                    saved=saved_path,
                )
            )
    else:
        print(f"frame_id={frame_id} detections=0 saved={saved_path}")

    if display:
        _show_frame(overlay)


def _show_frame(frame_rgb: object) -> None:
    try:
        import cv2
    except ImportError as exc:
        raise DetectorError("--display requires the 'opencv-python' package") from exc

    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    cv2.imshow("Phase 1 Detector Test", frame_bgr)
    cv2.waitKey(1)


if __name__ == "__main__":
    raise SystemExit(main())
