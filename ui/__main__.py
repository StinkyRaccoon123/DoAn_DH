"""Run the viewer from the repository root with python -m ui."""

from argparse import ArgumentParser
from pathlib import Path
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .app import MainWindow
from .jobs import AnalysisCommand
from .style import STYLESHEET


def main() -> int:
    parser = ArgumentParser(description="Review front and rear vehicle videos and export analysis results.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--demo", action="store_true", help="Load the bundled sample videos and result.")
    source.add_argument("--result", type=Path, help="Open a result folder containing manifest.json.")
    parser.add_argument("--ai-program", help="The AI executable or its Python interpreter.")
    parser.add_argument("--ai-arg", action="append", default=[], help="An argument before the app-supplied arguments.")
    parser.add_argument("--runs-dir", type=Path, help="Directory for analysis runs.")
    args = parser.parse_args()

    app = QApplication([sys.argv[0]])
    app.setApplicationName("Theo dõi phương tiện")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    command = AnalysisCommand(args.ai_program, tuple(args.ai_arg)) if args.ai_program else None
    window = MainWindow(command, args.runs_dir)
    window.show()
    if args.demo:
        QTimer.singleShot(0, window.open_sample)
    elif args.result:
        QTimer.singleShot(0, lambda: window.open_bundle(args.result))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
