"""Object detector placeholder.

Phase 0 does not load YOLO or run inference.
"""


class Detector:
    """Placeholder detector interface for later phases."""

    def detect(self, frame: object) -> list[object]:
        raise NotImplementedError("Detector support starts in Phase 1")
