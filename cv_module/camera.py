"""Camera abstraction placeholder.

Phase 0 does not initialize camera hardware.
"""


class Camera:
    """Placeholder camera interface for later phases."""

    def open(self) -> None:
        raise NotImplementedError("Camera support starts in Phase 1")
