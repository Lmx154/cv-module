"""Application entry point for the CV module."""

from cv_module.config import load_config
from cv_module.logger import get_logger
from cv_module.state_machine import CVState, CVStateMachine


def main() -> int:
    """Start the Phase 0 CV module skeleton."""
    config = load_config()
    logger = get_logger(config.log_level)
    state_machine = CVStateMachine(initial_state=CVState.SEARCH)

    logger.info("CV module started")
    logger.info("State: %s", state_machine.state.value)
    logger.info("No camera/detector initialized yet")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
