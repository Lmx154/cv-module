"""Capture frames from a camera backend."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

from cv_module.camera import CameraError, create_camera
from cv_module.config import load_config
from cv_module.detector import save_frame


def main() -> int:
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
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
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--save-dir", type=Path, default=Path("artifacts/camera"))
    parser.add_argument("--display", action="store_true")
    args = parser.parse_args()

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
        transform = _transform_label(args.flip_horizontal, args.flip_vertical, args.rotate)
        print(f"camera_started backend={args.backend} frames={args.frames} transform={transform}")

        for index in range(args.frames):
            start = perf_counter()
            frame = camera.read()
            read_ms = (perf_counter() - start) * 1000.0

            saved_path = None
            if index == 0 or index == args.frames - 1:
                saved_path = save_frame(args.save_dir / f"frame_{frame.frame_id:04d}.jpg", frame.image)

            print(
                "frame_id={frame_id} source={source} shape={shape} read_ms={read_ms:.1f}{saved}".format(
                    frame_id=frame.frame_id,
                    source=frame.source,
                    shape=tuple(frame.image.shape),
                    read_ms=read_ms,
                    saved=f" saved={saved_path}" if saved_path else "",
                )
            )

            if args.display:
                _show_frame(frame.image)
    except CameraError as exc:
        print(f"camera_error: {exc}")
        return 1
    finally:
        camera.close()

    return 0


def _show_frame(frame_rgb: object) -> None:
    try:
        import cv2
    except ImportError as exc:
        raise CameraError("--display requires the 'opencv-python' package") from exc

    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    cv2.imshow("Phase 1 Camera Test", frame_bgr)
    cv2.waitKey(1)


def _transform_label(flip_horizontal: bool, flip_vertical: bool, rotate: int) -> str:
    transforms: list[str] = []
    if rotate:
        transforms.append(f"rotate{rotate}")
    if flip_horizontal:
        transforms.append("flip_horizontal")
    if flip_vertical:
        transforms.append("flip_vertical")
    return "+".join(transforms) if transforms else "none"


if __name__ == "__main__":
    raise SystemExit(main())
