"""Shared message types for CV and flight-controller communication."""

from dataclasses import dataclass
from enum import Enum


class MessageType(Enum):
    """Known CV link message types."""

    CV_HEARTBEAT = "CV_HEARTBEAT"
    TARGET_REPORT = "TARGET_REPORT"
    LOCK_REQUEST = "LOCK_REQUEST"
    LOCK_ACCEPTED = "LOCK_ACCEPTED"
    LOCK_REJECTED = "LOCK_REJECTED"
    CV_SETPOINT = "CV_SETPOINT"
    TARGET_LOST = "TARGET_LOST"
    ENTER_VERIFY = "ENTER_VERIFY"
    VERIFY_STATUS = "VERIFY_STATUS"
    VERIFY_REPORT = "VERIFY_REPORT"
    ABORT_LOCK = "ABORT_LOCK"


@dataclass(frozen=True)
class CVHeartbeat:
    """Minimal heartbeat message model."""

    seq: int
    module: str = "cv_module"
    type: MessageType = MessageType.CV_HEARTBEAT
