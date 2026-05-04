"""CV autonomy state definitions."""

from dataclasses import dataclass
from enum import Enum


class CVState(Enum):
    """High-level CV module states."""

    SEARCH = "SEARCH"
    LOCK = "LOCK"
    VERIFY = "VERIFY"


@dataclass
class CVStateMachine:
    """Minimal Phase 0 state holder."""

    initial_state: CVState = CVState.SEARCH

    def __post_init__(self) -> None:
        self.state = self.initial_state

    def transition_to(self, next_state: CVState) -> None:
        self.state = next_state
