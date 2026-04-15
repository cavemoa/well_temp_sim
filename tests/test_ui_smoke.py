from __future__ import annotations

from pathlib import Path
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtWidgets import QApplication

from welltempsim.ui import MainWindow


def test_main_window_smoke():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert window.windowTitle() == "WellTempSim"
        assert window.engine.construction is not None
        assert len(window.engine.construction.casing_strings) == 4
        assert window.run_btn.text() == "Run Simulation"
        assert window.rate_combo.currentText() == "1 hr/sec"
        window.toggle_run_pause()
        assert window.timer.isActive()
        assert window.run_btn.text() == "Pause Simulation"
        window.toggle_run_pause()
        assert not window.timer.isActive()
        assert window.run_btn.text() == "Resume Simulation"
        window.toggle_run_pause()
        assert window.timer.isActive()
        for _ in range(3):
            window.update_simulation()
        assert window.engine.elapsed_time >= 0.0
        assert window.history_data["time_h"]
    finally:
        window.timer.stop()
        window.close()
