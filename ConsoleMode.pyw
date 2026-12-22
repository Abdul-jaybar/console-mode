"""Double-click to start Console Mode (runs without a console window)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from consolemode.app import main  # noqa: E402

sys.exit(main())
