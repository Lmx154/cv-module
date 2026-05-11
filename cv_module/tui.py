"""Interactive terminal launcher for the CV dashboard."""

from __future__ import annotations

import argparse
import curses
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from cv_module.dashboard_settings import (
    BACKENDS,
    CONFIDENCE_VALUES,
    DEFAULT_CONFIG_PATH,
    DETECT_EVERY_VALUES,
    FPS_VALUES,
    INFERENCE_SIZE_VALUES,
    LOG_EVERY_VALUES,
    ROTATIONS,
    DashboardSettings,
    build_dashboard_command,
    format_command,
    load_settings,
    save_settings,
)


@dataclass(frozen=True)
class MenuItem:
    label: str
    get_value: Callable[[DashboardSettings], str]
    adjust: Callable[[DashboardSettings, int], None]
    edit: Callable[[DashboardSettings, curses.window], None] | None = None


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure and launch the CV dashboard.")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to the saved TUI config. Defaults to {DEFAULT_CONFIG_PATH}.",
    )
    parser.add_argument(
        "--print-command",
        action="store_true",
        help="Print the saved/default dashboard command without opening the interactive TUI.",
    )
    parser.add_argument(
        "--reset-config",
        action="store_true",
        help="Ignore saved settings and start from defaults for this launch.",
    )
    args = parser.parse_args()

    settings = DashboardSettings() if args.reset_config else load_settings(args.config)
    if args.print_command:
        print(format_command(build_dashboard_command(settings)))
        return 0

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("cv-tui needs an interactive terminal. Use --print-command for a command preview.")
        return 2

    command = curses.wrapper(_run_menu, settings)
    if command is None:
        print("Dashboard launch cancelled.")
        return 0

    save_settings(settings, args.config)
    print(f"Saved launcher config to {args.config}")
    print("Launching:")
    print(format_command(command))
    return subprocess.call(command)


def _run_menu(stdscr: curses.window, settings: DashboardSettings) -> list[str] | None:
    curses.curs_set(0)
    stdscr.keypad(True)
    selected = 0
    items = _menu_items()

    while True:
        _draw(stdscr, settings, items, selected)
        key = stdscr.getch()

        if key in (ord("q"), ord("Q"), 27):
            return None
        if key in (curses.KEY_UP, ord("k")):
            selected = (selected - 1) % len(items)
        elif key in (curses.KEY_DOWN, ord("j")):
            selected = (selected + 1) % len(items)
        elif key in (curses.KEY_LEFT, ord("h")):
            items[selected].adjust(settings, -1)
        elif key in (curses.KEY_RIGHT, ord("l"), ord(" ")):
            items[selected].adjust(settings, 1)
        elif key in (ord("e"), ord("E")) and items[selected].edit is not None:
            items[selected].edit(settings, stdscr)
        elif key in (10, 13):
            return build_dashboard_command(settings)


def _draw(
    stdscr: curses.window,
    settings: DashboardSettings,
    items: list[MenuItem],
    selected: int,
) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    title = "CV Dashboard Launcher"
    subtitle = "Up/Down select  Left/Right or Space change  E edit text  Enter launch  Q quit"
    command = format_command(build_dashboard_command(settings))

    stdscr.addnstr(0, 2, title, width - 4, curses.A_BOLD)
    stdscr.addnstr(1, 2, subtitle, width - 4)
    stdscr.hline(2, 0, "-", width)

    for index, item in enumerate(items):
        y = index + 4
        if y >= height - 5:
            break

        marker = ">" if index == selected else " "
        line = f"{marker} {item.label:<20} {item.get_value(settings)}"
        attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
        stdscr.addnstr(y, 2, line, width - 4, attr)

    stdscr.hline(height - 4, 0, "-", width)
    stdscr.addnstr(height - 3, 2, "Command preview:", width - 4, curses.A_BOLD)
    stdscr.addnstr(height - 2, 2, command, width - 4)
    stdscr.refresh()


def _menu_items() -> list[MenuItem]:
    return [
        MenuItem("Camera backend", lambda s: s.backend, lambda s, d: _cycle_attr(s, "backend", BACKENDS, d)),
        MenuItem("Host", lambda s: s.host, _noop, lambda s, w: _edit_str(s, "host", w)),
        MenuItem("Port", lambda s: str(s.port), lambda s, d: _step_int(s, "port", d, 1, 65535), lambda s, w: _edit_int(s, "port", w, 1, 65535)),
        MenuItem("Resolution", lambda s: f"{s.width}x{s.height}", _cycle_resolution),
        MenuItem("Camera device", lambda s: str(s.device), lambda s, d: _step_int(s, "device", d, 0, 32), lambda s, w: _edit_int(s, "device", w, 0, 32)),
        MenuItem("Rotate", lambda s: f"{s.rotate} deg", lambda s, d: _cycle_attr(s, "rotate", ROTATIONS, d)),
        MenuItem("Flip horizontal", lambda s: _on_off(s.flip_horizontal), lambda s, _d: _toggle(s, "flip_horizontal")),
        MenuItem("Flip vertical", lambda s: _on_off(s.flip_vertical), lambda s, _d: _toggle(s, "flip_vertical")),
        MenuItem("Detector", lambda s: "mock" if s.mock_detector else "YOLO", lambda s, _d: _toggle(s, "mock_detector")),
        MenuItem("YOLO model", lambda s: s.model, _noop, lambda s, w: _edit_str(s, "model", w)),
        MenuItem("Confidence", lambda s: f"{s.confidence:.2f}", lambda s, d: _cycle_attr(s, "confidence", CONFIDENCE_VALUES, d)),
        MenuItem("Inference size", lambda s: str(s.inference_size), lambda s, d: _cycle_attr(s, "inference_size", INFERENCE_SIZE_VALUES, d)),
        MenuItem("Target FPS", lambda s: f"{s.target_fps:g}", lambda s, d: _cycle_attr(s, "target_fps", FPS_VALUES, d)),
        MenuItem("Detect every frames", lambda s: str(s.detect_every_frames), lambda s, d: _cycle_attr(s, "detect_every_frames", DETECT_EVERY_VALUES, d)),
        MenuItem("Terminal logging", lambda s: _on_off(s.log_detections), lambda s, _d: _toggle(s, "log_detections")),
        MenuItem("Write JSONL log", lambda s: _on_off(s.write_log_file), lambda s, _d: _toggle(s, "write_log_file")),
        MenuItem("Log every frames", lambda s: str(s.log_every_frames), lambda s, d: _cycle_attr(s, "log_every_frames", LOG_EVERY_VALUES, d)),
        MenuItem("Log file", lambda s: s.log_file, _noop, lambda s, w: _edit_str(s, "log_file", w)),
    ]


def _cycle_attr(settings: DashboardSettings, attr: str, values: list[object], direction: int) -> None:
    current = getattr(settings, attr)
    index = values.index(current)
    setattr(settings, attr, values[(index + direction) % len(values)])


def _cycle_resolution(settings: DashboardSettings, direction: int) -> None:
    values = [(640, 480), (800, 600), (1280, 720), (1536, 864)]
    current = (settings.width, settings.height)
    index = values.index(current) if current in values else 0
    settings.width, settings.height = values[(index + direction) % len(values)]


def _toggle(settings: DashboardSettings, attr: str) -> None:
    setattr(settings, attr, not getattr(settings, attr))


def _step_int(settings: DashboardSettings, attr: str, direction: int, minimum: int, maximum: int) -> None:
    setattr(settings, attr, min(maximum, max(minimum, getattr(settings, attr) + direction)))


def _noop(_settings: DashboardSettings, _direction: int) -> None:
    return


def _on_off(value: bool) -> str:
    return "on" if value else "off"


def _edit_str(settings: DashboardSettings, attr: str, stdscr: curses.window) -> None:
    value = _prompt(stdscr, f"Enter {attr.replace('_', ' ')}", str(getattr(settings, attr)))
    if value:
        setattr(settings, attr, value)


def _edit_int(
    settings: DashboardSettings,
    attr: str,
    stdscr: curses.window,
    minimum: int,
    maximum: int,
) -> None:
    value = _prompt(stdscr, f"Enter {attr.replace('_', ' ')}", str(getattr(settings, attr)))
    if not value:
        return
    try:
        parsed = int(value)
    except ValueError:
        return
    setattr(settings, attr, min(maximum, max(minimum, parsed)))


def _prompt(stdscr: curses.window, label: str, current: str) -> str:
    curses.curs_set(1)
    height, width = stdscr.getmaxyx()
    prompt = f"{label} [{current}]: "
    stdscr.move(height - 1, 0)
    stdscr.clrtoeol()
    stdscr.addnstr(height - 1, 2, prompt, width - 4)
    stdscr.refresh()
    curses.echo()
    try:
        raw = stdscr.getstr(height - 1, min(width - 2, len(prompt) + 2), 160)
    finally:
        curses.noecho()
        curses.curs_set(0)

    return raw.decode("utf-8").strip()


if __name__ == "__main__":
    raise SystemExit(main())
