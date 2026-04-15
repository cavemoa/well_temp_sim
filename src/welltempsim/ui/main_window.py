from __future__ import annotations

from pathlib import Path
import time

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from welltempsim.config_loader import load_geometry_catalog, load_thermal_model_config
from welltempsim.domain import BitSize, CasingString, OpenHoleSection, TubularSpec, WellConstruction
from welltempsim.plotting.well_schematic import draw_well_schematic
from welltempsim.simulation.engine import WellboreSimulationEngine
from welltempsim.ui.casing_program_table import (
    CasingProgramRow,
    CasingProgramTableModel,
    ComboOptionsDelegate,
    DepthSpinDelegate,
)
from welltempsim.units import gpm_to_m3s, m3s_to_gpm


class MainWindow(QMainWindow):
    RATE_PRESETS = (
        ("10 mins/sec", 10.0 / 60.0),
        ("30 mins/sec", 30.0 / 60.0),
        ("1 hr/sec", 1.0),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WellTempSim")
        self.setGeometry(100, 100, 1380, 860)

        self.repo_root = Path(__file__).resolve().parents[3]
        self.config_dir = self.repo_root / "config"
        self.geometry_catalog = load_geometry_catalog(self.config_dir)
        self.thermal_config = load_thermal_model_config(self.config_dir)
        self.engine = WellboreSimulationEngine(self.thermal_config)

        self.ui_interval_ms = 50
        self.sim_hours_per_second = 1.0
        self.max_internal_dt = 30.0
        self.max_solver_steps_per_tick = 400
        self.has_started = False
        self._syncing_geometry_controls = False
        self.last_wall_time: float | None = None
        self.sim_time_backlog = 0.0
        self.last_internal_dt = 0.0
        self.last_solver_steps = 0
        self.last_advanced_seconds = 0.0
        self.well_diagram_x_scale = 12.0
        self.casing_program_model: CasingProgramTableModel | None = None
        self.history_data = {
            "time_h": [],
            "surface_in": [],
            "surface_out": [],
            "tank": [],
            "bit": [],
        }

        main_widget = QWidget()
        layout = QHBoxLayout(main_widget)

        control_panel = QWidget()
        control_layout = QVBoxLayout(control_panel)
        control_layout.addWidget(self.build_simulation_group())

        self.control_tabs = QTabWidget()
        self.control_tabs.setTabPosition(QTabWidget.West)
        self.control_tabs.addTab(self.wrap_in_tab(self.build_well_profile_group()), "Formation And Depth")
        self.control_tabs.addTab(self.wrap_in_tab(self.build_geometry_group()), "Well Geometry")
        self.control_tabs.addTab(self.wrap_in_tab(self.build_operating_group()), "Fluid And Cooling")
        self.control_tabs.addTab(self.wrap_in_tab(self.build_history_group()), "History Plot")
        self.control_tabs.addTab(self.wrap_in_tab(self.build_summary_group()), "Current State")
        control_layout.addWidget(self.control_tabs, 1)
        layout.addWidget(control_panel, 1)

        self.fig = Figure(figsize=(7.2, 8.8))
        self.canvas = FigureCanvas(self.fig)
        grid = self.fig.add_gridspec(
            2,
            2,
            width_ratios=[1.2, 2.5],
            height_ratios=[3, 1],
            left=0.06,
            right=0.985,
            top=0.965,
            bottom=0.07,
            wspace=0.04,
            hspace=0.20,
        )
        self.ax_diagram = self.fig.add_subplot(grid[0, 0])
        self.ax_profile = self.fig.add_subplot(grid[0, 1], sharey=self.ax_diagram)
        self.ax_history = self.fig.add_subplot(grid[1, :])
        layout.addWidget(self.canvas, 3)

        self.setCentralWidget(main_widget)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_simulation)

        self.apply_user_inputs(reset_state=True, refresh=False)
        self.init_plot()
        self.refresh_view()
        self.update_button_text()

    @staticmethod
    def create_spinbox(minimum, maximum, value, step, decimals=1):
        spinbox = QDoubleSpinBox()
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        spinbox.setSingleStep(step)
        spinbox.setDecimals(decimals)
        return spinbox

    @staticmethod
    def wrap_in_tab(widget: QWidget) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(widget)
        layout.addStretch()
        return container

    def default_casing_program_rows(self) -> list[CasingProgramRow]:
        rows: list[CasingProgramRow] = []
        for entry in self.geometry_catalog.upper_casing_program:
            rows.append(
                CasingProgramRow(
                    name=entry.name,
                    role=entry.role,
                    casing_name=entry.tubular.name,
                    shoe_depth_m=entry.shoe_depth_m,
                    cement_top_m=entry.cement_top_m,
                    fill_above_cement=entry.fill_above_cement,
                    top_depth_m=entry.top_depth_m,
                )
            )

        defaults = self.thermal_config.defaults
        rows.append(
            CasingProgramRow(
                name="Production casing",
                role="production",
                casing_name=self.geometry_catalog.default_casing_name,
                shoe_depth_m=defaults.casing_shoe_m_tvd,
                cement_top_m=defaults.cement_top_m_tvd,
                fill_above_cement="water",
                top_depth_m=0.0,
            )
        )
        return rows

    def build_well_profile_group(self):
        defaults = self.thermal_config.defaults
        group = QGroupBox("Formation And Depth")
        form = QFormLayout()

        self.surface_temp_spin = self.create_spinbox(
            -10.0, 60.0, defaults.surface_temp_degc, 0.5, decimals=1
        )
        self.gradient_spin = self.create_spinbox(
            0.0,
            10.0,
            defaults.geothermal_gradient_degc_per_m * 100.0,
            0.1,
            decimals=2,
        )
        self.tvd_spin = self.create_spinbox(100.0, 12000.0, defaults.td_m_tvd, 50.0, decimals=0)
        self.casing_shoe_spin = self.create_spinbox(
            0.0, 11999.0, defaults.casing_shoe_m_tvd, 50.0, decimals=0
        )
        self.cement_top_spin = self.create_spinbox(
            0.0, 11999.0, defaults.cement_top_m_tvd, 50.0, decimals=0
        )

        self.profile_status = QLabel("")
        self.profile_status.setWordWrap(True)

        form.addRow("Surface temp (degC):", self.surface_temp_spin)
        form.addRow("Gradient (degC/100m):", self.gradient_spin)
        form.addRow("TD (m TVD):", self.tvd_spin)
        form.addRow("Production shoe (m TVD):", self.casing_shoe_spin)
        form.addRow("Production cement top (m TVD):", self.cement_top_spin)
        form.addRow("Profile:", self.profile_status)
        group.setLayout(form)

        self.surface_temp_spin.valueChanged.connect(self.apply_user_inputs)
        self.gradient_spin.valueChanged.connect(self.apply_user_inputs)
        self.tvd_spin.valueChanged.connect(self.apply_user_inputs)
        self.casing_shoe_spin.valueChanged.connect(self.on_production_depth_spin_changed)
        self.cement_top_spin.valueChanged.connect(self.on_production_depth_spin_changed)
        return group

    def build_geometry_group(self):
        group = QGroupBox("Well Geometry")
        layout = QVBoxLayout()
        form = QFormLayout()

        self.drill_pipe_combo = QComboBox()
        for drill_pipe in self.geometry_catalog.drill_pipe_options:
            self.drill_pipe_combo.addItem(drill_pipe.name, drill_pipe)
        default_drill_pipe_index = self.drill_pipe_combo.findText(self.geometry_catalog.default_drill_pipe_name)
        if default_drill_pipe_index >= 0:
            self.drill_pipe_combo.setCurrentIndex(default_drill_pipe_index)

        self.bit_combo = QComboBox()
        for bit in self.geometry_catalog.bit_sizes:
            self.bit_combo.addItem(bit.name, bit)
        default_bit_index = self.bit_combo.findText(self.geometry_catalog.default_bit_name)
        if default_bit_index >= 0:
            self.bit_combo.setCurrentIndex(default_bit_index)

        self.drill_pipe_selection_label = QLabel("")
        self.casing_selection_label = QLabel("")
        self.bit_selection_label = QLabel("")
        self.construction_note_label = QLabel(
            "Each row defines one casing string. The selected casing controls the casing body ID and "
            "associated hole size. Below the cement top the annulus is treated as cement; above it "
            "you can choose the fill shown in the table."
        )
        self.geometry_status = QLabel("")
        for label in (
            self.drill_pipe_selection_label,
            self.casing_selection_label,
            self.bit_selection_label,
            self.construction_note_label,
            self.geometry_status,
        ):
            label.setWordWrap(True)

        form.addRow("Drill pipe:", self.drill_pipe_combo)
        form.addRow("Drill pipe details:", self.drill_pipe_selection_label)
        form.addRow("Production casing details:", self.casing_selection_label)
        form.addRow("Bit size:", self.bit_combo)
        form.addRow("Bit details:", self.bit_selection_label)
        layout.addLayout(form)

        self.casing_program_model = CasingProgramTableModel(
            self.geometry_catalog,
            self.default_casing_program_rows(),
        )
        self.casing_program_model.dataChanged.connect(self.on_casing_program_changed)

        self.casing_program_table = QTableView()
        self.casing_program_table.setModel(self.casing_program_model)
        self.casing_program_table.setAlternatingRowColors(True)
        self.casing_program_table.setMinimumHeight(190)
        self.casing_program_table.verticalHeader().setVisible(False)
        self.casing_program_table.horizontalHeader().setStretchLastSection(True)
        self.casing_program_table.horizontalHeader().setSectionResizeMode(
            CasingProgramTableModel.COLUMN_STRING,
            QHeaderView.ResizeToContents,
        )
        self.casing_program_table.horizontalHeader().setSectionResizeMode(
            CasingProgramTableModel.COLUMN_CASING,
            QHeaderView.Stretch,
        )
        self.casing_program_table.horizontalHeader().setSectionResizeMode(
            CasingProgramTableModel.COLUMN_HOLE,
            QHeaderView.ResizeToContents,
        )
        self.casing_program_table.horizontalHeader().setSectionResizeMode(
            CasingProgramTableModel.COLUMN_SHOE,
            QHeaderView.ResizeToContents,
        )
        self.casing_program_table.horizontalHeader().setSectionResizeMode(
            CasingProgramTableModel.COLUMN_CEMENT_TOP,
            QHeaderView.ResizeToContents,
        )

        casing_delegate = ComboOptionsDelegate(
            [(entry.name, entry.name) for entry in self.geometry_catalog.casing_options],
            self.casing_program_table,
        )
        fill_delegate = ComboOptionsDelegate(
            [("Water", "water"), ("Cement", "cement")],
            self.casing_program_table,
        )
        depth_delegate = DepthSpinDelegate(self.casing_program_table)
        self.casing_program_table.setItemDelegateForColumn(
            CasingProgramTableModel.COLUMN_CASING,
            casing_delegate,
        )
        self.casing_program_table.setItemDelegateForColumn(
            CasingProgramTableModel.COLUMN_SHOE,
            depth_delegate,
        )
        self.casing_program_table.setItemDelegateForColumn(
            CasingProgramTableModel.COLUMN_CEMENT_TOP,
            depth_delegate,
        )
        self.casing_program_table.setItemDelegateForColumn(
            CasingProgramTableModel.COLUMN_FILL,
            fill_delegate,
        )

        table_label = QLabel("Casing program")
        layout.addWidget(table_label)
        layout.addWidget(self.casing_program_table)
        layout.addWidget(self.construction_note_label)
        layout.addWidget(self.geometry_status)
        group.setLayout(layout)

        self.drill_pipe_combo.currentIndexChanged.connect(self.apply_user_inputs)
        self.bit_combo.currentIndexChanged.connect(self.apply_user_inputs)
        return group

    def build_operating_group(self):
        group = QGroupBox("Fluid And Cooling")
        form = QFormLayout()

        self.mud_combo = QComboBox()
        self.mud_combo.addItem("Water-based mud", "WBM")
        self.mud_combo.addItem("Synthetic-based mud", "SBM")
        self.mud_combo.setCurrentIndex(self.mud_combo.findData("SBM"))

        self.sbm_water_spin = self.create_spinbox(0.0, 95.0, 30.0, 1.0)
        self.flow_spin = self.create_spinbox(
            0.0, 2000.0, m3s_to_gpm(self.thermal_config.defaults.flow_rate_m3s), 5.0, decimals=0
        )
        self.tank_volume_spin = self.create_spinbox(
            50.0, 5000.0, self.thermal_config.defaults.active_tank_bbl, 5.0, decimals=1
        )
        self.cooling_spin = self.create_spinbox(0.0, 2000.0, 0.0, 10.0)

        form.addRow("Mud type:", self.mud_combo)
        form.addRow("SBM water (% vol):", self.sbm_water_spin)
        form.addRow("Flow rate (US gpm):", self.flow_spin)
        form.addRow("Active tank (bbl):", self.tank_volume_spin)
        form.addRow("Cooling duty (kW):", self.cooling_spin)
        group.setLayout(form)

        self.mud_combo.currentIndexChanged.connect(self.apply_user_inputs)
        self.sbm_water_spin.valueChanged.connect(self.apply_user_inputs)
        self.flow_spin.valueChanged.connect(self.apply_user_inputs)
        self.tank_volume_spin.valueChanged.connect(self.apply_user_inputs)
        self.cooling_spin.valueChanged.connect(self.apply_user_inputs)
        return group

    def build_simulation_group(self):
        group = QGroupBox("Simulation")
        layout = QVBoxLayout()

        self.run_btn = QPushButton("Run Simulation")
        self.run_btn.clicked.connect(self.toggle_run_pause)
        layout.addWidget(self.run_btn)

        self.mode_btn = QPushButton()
        self.mode_btn.clicked.connect(self.toggle_circulation)
        layout.addWidget(self.mode_btn)

        self.reset_btn = QPushButton("Reset State")
        self.reset_btn.clicked.connect(self.reset_simulation)
        layout.addWidget(self.reset_btn)

        timing_form = QFormLayout()
        self.rate_combo = QComboBox()
        for label, value in self.RATE_PRESETS:
            self.rate_combo.addItem(label, value)
        default_index = self.rate_combo.findData(self.sim_hours_per_second)
        if default_index >= 0:
            self.rate_combo.setCurrentIndex(default_index)
        timing_form.addRow("Rate:", self.rate_combo)
        layout.addLayout(timing_form)

        group.setLayout(layout)

        self.rate_combo.currentIndexChanged.connect(self.update_timing_controls)
        return group

    def build_history_group(self):
        group = QGroupBox("History Plot")
        layout = QVBoxLayout()
        checkbox_grid = QGridLayout()

        self.history_surface_in_check = QCheckBox("Surface inlet")
        self.history_surface_out_check = QCheckBox("Surface return")
        self.history_tank_check = QCheckBox("Tank temperature")
        self.history_bit_check = QCheckBox("Bit temperature")

        checkboxes = (
            self.history_surface_in_check,
            self.history_surface_out_check,
            self.history_tank_check,
            self.history_bit_check,
        )
        for checkbox in checkboxes:
            checkbox.setChecked(True)
            checkbox.toggled.connect(self.refresh_view)

        for index, checkbox in enumerate(checkboxes):
            checkbox_grid.addWidget(checkbox, index // 2, index % 2)

        note = QLabel(
            "Surface inlet follows the drill-pipe temperature at the standpipe entry. During "
            "circulation it is usually close to the mixed tank temperature."
        )
        note.setWordWrap(True)

        layout.addLayout(checkbox_grid)
        layout.addWidget(note)
        group.setLayout(layout)
        return group

    def build_summary_group(self):
        group = QGroupBox("Current State")
        layout = QVBoxLayout()

        self.mode_label = QLabel("")
        self.time_label = QLabel("")
        self.rate_label = QLabel("")
        self.fluid_label = QLabel("")
        self.tank_label = QLabel("")
        self.circulation_label = QLabel("")
        self.inlet_label = QLabel("")
        self.return_label = QLabel("")
        self.bit_label = QLabel("")
        self.area_label = QLabel("")
        self.velocity_label = QLabel("")
        self.transfer_label = QLabel("")
        self.config_label = QLabel("")

        for label in (
            self.mode_label,
            self.time_label,
            self.rate_label,
            self.fluid_label,
            self.tank_label,
            self.circulation_label,
            self.inlet_label,
            self.return_label,
            self.bit_label,
            self.area_label,
            self.velocity_label,
            self.transfer_label,
            self.config_label,
        ):
            label.setWordWrap(True)
            layout.addWidget(label)

        group.setLayout(layout)
        return group

    def selected_drill_pipe(self) -> TubularSpec:
        drill_pipe = self.drill_pipe_combo.currentData()
        if drill_pipe is None:
            return self.geometry_catalog.drill_pipe_options[0]
        return drill_pipe

    def selected_bit(self) -> BitSize:
        bit = self.bit_combo.currentData()
        if bit is None:
            return self.geometry_catalog.bit_sizes[0]
        return bit

    def production_program_row(self) -> CasingProgramRow:
        if self.casing_program_model is None:
            raise RuntimeError("Casing program model is not initialized.")
        return self.casing_program_model.production_row()

    def sync_production_depth_spins_from_table(self) -> None:
        if self.casing_program_model is None:
            return
        production_row = self.casing_program_model.production_row()
        self._syncing_geometry_controls = True
        try:
            self.casing_shoe_spin.blockSignals(True)
            self.cement_top_spin.blockSignals(True)
            self.casing_shoe_spin.setValue(production_row.shoe_depth_m)
            self.cement_top_spin.setValue(production_row.cement_top_m)
        finally:
            self.casing_shoe_spin.blockSignals(False)
            self.cement_top_spin.blockSignals(False)
            self._syncing_geometry_controls = False

    def on_production_depth_spin_changed(self, *_args) -> None:
        if self._syncing_geometry_controls or self.casing_program_model is None:
            return

        self._syncing_geometry_controls = True
        try:
            self.casing_program_model.set_production_depths(
                self.casing_shoe_spin.value(),
                self.cement_top_spin.value(),
            )
        finally:
            self._syncing_geometry_controls = False
        self.apply_user_inputs()

    def on_casing_program_changed(self, *_args) -> None:
        if self._syncing_geometry_controls:
            return
        self.sync_production_depth_spins_from_table()
        self.apply_user_inputs()

    def validate_profile_inputs(
        self,
        surface_temp: float,
        geo_gradient: float,
        depth_total: float,
        casing_shoe_depth: float,
        cement_top_depth: float,
    ) -> str:
        if depth_total <= 0.0:
            return "TD must be positive."
        if geo_gradient < 0.0:
            return "Geothermal gradient cannot be negative."
        if depth_total < 100.0:
            return "TD is too small for this model."
        if casing_shoe_depth < 0.0:
            return "Production shoe cannot be negative."
        if casing_shoe_depth >= depth_total:
            return "Production shoe must be shallower than TD."
        if cement_top_depth < 0.0:
            return "Production cement top cannot be negative."
        if cement_top_depth > casing_shoe_depth:
            return "Production cement top must be shallower than or equal to the shoe."
        return ""

    def build_active_construction(self, depth_total: float) -> WellConstruction:
        drill_pipe = self.selected_drill_pipe()
        bit = self.selected_bit()
        if self.casing_program_model is None:
            raise RuntimeError("Casing program model is not initialized.")

        casing_strings: list[CasingString] = []
        for row in self.casing_program_model.rows():
            casing_strings.append(
                CasingString(
                    name=row.name,
                    tubular=self.geometry_catalog.casing_by_name(row.casing_name),
                    shoe_depth_m=row.shoe_depth_m,
                    cement_top_m=row.cement_top_m,
                    top_depth_m=row.top_depth_m,
                    fill_above_cement=row.fill_above_cement,
                    role=row.role,
                )
            )

        production_row = self.casing_program_model.production_row()

        return WellConstruction(
            casing_strings=tuple(sorted(casing_strings, key=lambda item: item.shoe_depth_m)),
            open_hole=OpenHoleSection(
                name="Open hole",
                diameter_in=bit.diameter_in,
                top_depth_m=production_row.shoe_depth_m,
                bottom_depth_m=depth_total,
            ),
            drill_pipe=drill_pipe,
        )

    def update_timing_controls(self, *_args):
        rate_value = self.rate_combo.currentData()
        if rate_value is None:
            rate_value = self.RATE_PRESETS[-1][1]
        self.sim_hours_per_second = float(rate_value)
        if self.timer.isActive():
            self.sync_wall_clock()
        self.refresh_view()

    def sync_wall_clock(self, reset_backlog=False):
        self.last_wall_time = time.perf_counter()
        if reset_backlog:
            self.sim_time_backlog = 0.0
            self.last_internal_dt = 0.0
            self.last_solver_steps = 0
            self.last_advanced_seconds = 0.0

    def apply_user_inputs(self, *_args, reset_state=False, refresh=True):
        surface_temp = self.surface_temp_spin.value()
        geo_gradient = self.gradient_spin.value() / 100.0
        depth_total = self.tvd_spin.value()
        production_row = self.production_program_row()
        casing_shoe_depth = production_row.shoe_depth_m
        cement_top_depth = production_row.cement_top_m
        flow_rate = gpm_to_m3s(self.flow_spin.value())
        tank_volume_bbl = self.tank_volume_spin.value()
        cooling_power = self.cooling_spin.value() * 1000.0
        mud_type = self.mud_combo.currentData()
        sbm_water_fraction = self.sbm_water_spin.value() / 100.0

        profile_error = self.validate_profile_inputs(
            surface_temp,
            geo_gradient,
            depth_total,
            casing_shoe_depth,
            cement_top_depth,
        )
        if profile_error:
            self.profile_status.setText(profile_error)
            self.profile_status.setStyleSheet("color: #b00020;")
            self.geometry_status.setText("Waiting for valid geometry and construction input")
            self.geometry_status.setStyleSheet("color: #616161;")
            return False

        try:
            construction = self.build_active_construction(depth_total)
            validation_errors = construction.validate()
        except ValueError as exc:
            validation_errors = [str(exc)]

        if validation_errors:
            self.profile_status.setText(
                f"Production water-filled annulus to {cement_top_depth:.0f} m TVD, "
                f"cemented to shoe {casing_shoe_depth:.0f} m TVD, open hole to TD {depth_total:.0f} m TVD"
            )
            self.profile_status.setStyleSheet("color: #1b5e20;")
            self.geometry_status.setText(validation_errors[0])
            self.geometry_status.setStyleSheet("color: #b00020;")
            return False

        restart_needed = (
            reset_state
            or self.engine.construction != construction
            or abs(surface_temp - self.engine.surface_temp) > 1e-9
            or abs(geo_gradient - self.engine.geo_gradient) > 1e-9
            or abs(tank_volume_bbl - self.engine.tank_volume_bbl) > 1e-9
            or mud_type != self.engine.mud_type
            or abs(sbm_water_fraction - self.engine.sbm_water_fraction) > 1e-9
        )

        self.engine.set_well_profile(surface_temp, geo_gradient)
        self.engine.set_construction(construction)
        self.engine.set_operating_conditions(
            flow_rate=flow_rate,
            tank_volume_bbl=tank_volume_bbl,
            cooling_power=cooling_power,
            mud_type=mud_type,
            sbm_water_fraction=sbm_water_fraction,
        )

        production = construction.production_casing
        bit = construction.open_hole
        drill_pipe = construction.drill_pipe
        cement_thickness_mm = (production.hole_diameter_m - production.od_m) * 500.0

        self.profile_status.setText(
            f"Production water-filled annulus to {production.cement_top_m:.0f} m TVD, "
            f"cemented to shoe {production.shoe_depth_m:.0f} m TVD, open hole to TD {construction.total_depth_m:.0f} m TVD"
        )
        self.profile_status.setStyleSheet("color: #1b5e20;")
        self.drill_pipe_selection_label.setText(
            f"{drill_pipe.od_in:.3f} in OD, {drill_pipe.weight_lbft:.1f} lb/ft -> body ID {drill_pipe.id_m * 1000.0:.1f} mm"
        )
        self.casing_selection_label.setText(
            f"{production.od_in:.3f} in OD, {production.weight_lbft:.1f} lb/ft -> body ID "
            f"{production.id_m * 1000.0:.1f} mm | hole {production.hole_diameter_in:.3f} in | "
            f"cement sheath {cement_thickness_mm:.1f} mm radial"
        )
        self.bit_selection_label.setText(
            f"{bit.diameter_in:.3f} in -> open hole ID {bit.diameter_m * 1000.0:.1f} mm"
        )
        self.geometry_status.setText(
            f"Geometry OK | {len(construction.casing_strings)} casing strings in active program"
        )
        self.geometry_status.setStyleSheet("color: #1b5e20;")
        self.sbm_water_spin.setEnabled(mud_type == "SBM")

        if restart_needed:
            self.engine.reset_state()
            self.clear_history()
            self.record_history_point()
            if self.timer.isActive():
                self.sync_wall_clock(reset_backlog=True)

        if refresh:
            self.refresh_view()
        return True

    def init_plot(self):
        construction = self.engine.construction
        if construction is None:
            raise RuntimeError("Simulation construction was not initialized.")

        draw_well_schematic(self.ax_diagram, construction, self.well_diagram_x_scale)
        self.ax_profile.clear()
        self.ax_profile.set_title("Wellbore Temperature Profile")
        self.ax_profile.set_xlabel("Temperature (degC)")
        self.ax_profile.set_ylabel("")
        self.ax_profile.grid(True, linestyle="--", alpha=0.6)
        self.ax_profile.tick_params(axis="y", left=False, labelleft=False)

        self.line_geo, = self.ax_profile.plot(self.engine.T_geo, self.engine.z, "k--", label="Geothermal")
        self.line_pipe, = self.ax_profile.plot(self.engine.T_pipe, self.engine.z, "b-", label="Drill pipe")
        self.line_ann, = self.ax_profile.plot(self.engine.T_annulus, self.engine.z, "r-", label="Annulus")

        production = construction.production_casing
        self.casing_shoe_line = self.ax_profile.axhline(
            production.shoe_depth_m,
            color="orange",
            linestyle="--",
            linewidth=1.5,
            label="Casing shoe",
        )
        self.casing_shoe_label = self.ax_profile.text(
            0.98,
            production.shoe_depth_m,
            "Casing shoe",
            color="orange",
            ha="right",
            va="bottom",
            transform=self.ax_profile.get_yaxis_transform(),
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 1.5},
        )
        self.cement_top_line = self.ax_profile.axhline(
            production.cement_top_m,
            color="#00897b",
            linestyle="--",
            linewidth=1.5,
            label="Cement top",
        )
        self.cement_top_label = self.ax_profile.text(
            0.98,
            production.cement_top_m,
            "Cement top",
            color="#00897b",
            ha="right",
            va="bottom",
            transform=self.ax_profile.get_yaxis_transform(),
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 1.5},
        )

        self.ax_history.clear()
        self.ax_history.set_title("Temperature History")
        self.ax_history.set_xlabel("Simulation time (h)")
        self.ax_history.set_ylabel("Temperature (degC)")
        self.ax_history.grid(True, linestyle="--", alpha=0.6)
        self.history_lines = {
            "surface_in": self.ax_history.plot([], [], color="#1f77b4", label="Surface inlet")[0],
            "surface_out": self.ax_history.plot([], [], color="#d62728", label="Surface return")[0],
            "tank": self.ax_history.plot([], [], color="#2ca02c", label="Tank temperature")[0],
            "bit": self.ax_history.plot([], [], color="#9467bd", label="Bit temperature")[0],
        }
        self.update_axis_legend(self.ax_profile)
        self.update_axis_legend(self.ax_history)
        self.canvas.draw()

    def run_simulation(self):
        self.engine.pumps_on = True
        if not self.apply_user_inputs(reset_state=True):
            return

        self.timer.stop()
        self.sync_wall_clock(reset_backlog=True)
        self.timer.start(self.ui_interval_ms)
        self.has_started = True
        self.update_button_text()
        self.refresh_view()

    def toggle_run_pause(self):
        if not self.has_started:
            self.run_simulation()
            return

        if self.timer.isActive():
            self.timer.stop()
        else:
            self.sync_wall_clock()
            self.timer.start(self.ui_interval_ms)
        self.update_button_text()
        self.refresh_view()

    def toggle_circulation(self):
        if not self.has_started:
            return
        self.engine.pumps_on = not self.engine.pumps_on
        if self.timer.isActive():
            self.sync_wall_clock()
        self.refresh_view()
        self.update_button_text()

    def reset_simulation(self):
        self.timer.stop()
        self.has_started = False
        self.engine.pumps_on = True
        self.last_wall_time = None
        self.sim_time_backlog = 0.0
        self.last_internal_dt = 0.0
        self.last_solver_steps = 0
        self.last_advanced_seconds = 0.0
        self.apply_user_inputs(reset_state=True)
        self.update_button_text()

    def update_button_text(self):
        if not self.has_started:
            self.run_btn.setText("Run Simulation")
            self.run_btn.setStyleSheet(
                "QPushButton { background-color: #eceff1; color: #263238; font-weight: 600; }"
            )
        elif self.timer.isActive():
            self.run_btn.setText("Pause Simulation")
            self.run_btn.setStyleSheet(
                "QPushButton { background-color: #ef6c00; color: white; font-weight: 600; }"
            )
        else:
            self.run_btn.setText("Resume Simulation")
            self.run_btn.setStyleSheet(
                "QPushButton { background-color: #eceff1; color: #263238; font-weight: 600; }"
            )

        if self.engine.pumps_on:
            self.mode_btn.setText("Pumps Off")
            self.mode_btn.setStyleSheet(
                "QPushButton { background-color: #2e7d32; color: white; font-weight: 600; } "
                "QPushButton:disabled { background-color: #a5d6a7; color: #f5f5f5; }"
            )
        else:
            self.mode_btn.setText("Pumps On")
            self.mode_btn.setStyleSheet(
                "QPushButton { background-color: #eceff1; color: #263238; font-weight: 600; } "
                "QPushButton:disabled { background-color: #f0f0f0; color: #8a8a8a; }"
            )
        self.mode_btn.setEnabled(self.has_started)

    def clear_history(self):
        for values in self.history_data.values():
            values.clear()

    def record_history_point(self):
        if self.engine.T_pipe.size == 0 or self.engine.T_annulus.size == 0:
            return

        time_h = self.engine.elapsed_time / 3600.0
        values = {
            "surface_in": float(self.engine.T_pipe[0]),
            "surface_out": float(self.engine.T_annulus[0]),
            "tank": float(self.engine.T_tank),
            "bit": float(self.engine.T_pipe[-1]),
        }

        if self.history_data["time_h"] and abs(self.history_data["time_h"][-1] - time_h) < 1e-9:
            for key, value in values.items():
                self.history_data[key][-1] = value
            return

        self.history_data["time_h"].append(time_h)
        for key, value in values.items():
            self.history_data[key].append(value)

    @staticmethod
    def update_axis_legend(axis):
        handles, labels = axis.get_legend_handles_labels()
        visible = [
            (handle, label)
            for handle, label in zip(handles, labels)
            if hasattr(handle, "get_visible") and handle.get_visible()
        ]
        if visible:
            axis.legend(
                [handle for handle, _label in visible],
                [label for _handle, label in visible],
                loc="best",
            )
        else:
            legend = axis.get_legend()
            if legend is not None:
                legend.remove()

    def refresh_view(self, *_args):
        if self.engine.construction is None or self.engine.geometry_profile is None:
            return

        status = self.engine.get_status()
        self.record_history_point()

        def fmt_optional(value, precision):
            if value is None:
                return "n/a"
            return f"{value:.{precision}f}"

        if self.timer.isActive():
            run_state = "Running"
        elif self.has_started:
            run_state = "Paused"
        else:
            run_state = "Ready"

        flow_state = "Pumps on" if self.engine.pumps_on else "Pumps off"
        if self.engine.mud_type == "SBM":
            fluid_description = (
                f"Synthetic emulsion: {self.engine.sbm_water_fraction * 100.0:.0f}% water / "
                f"{(1.0 - self.engine.sbm_water_fraction) * 100.0:.0f}% Saraline 185V"
            )
        else:
            fluid_description = "Water-based mud"

        self.mode_label.setText(f"Mode: {run_state} | {flow_state} | {self.engine.mud_type}")
        self.time_label.setText(f"Simulated time: {self.engine.elapsed_time / 3600.0:.2f} h")
        selected_rate_label = self.rate_combo.currentText() if hasattr(self, "rate_combo") else f"{self.sim_hours_per_second:.2f} h/s"
        self.rate_label.setText(
            f"Rate: {selected_rate_label} ({self.sim_hours_per_second:.2f} h/s) | last solver dt: {self.last_internal_dt:.1f} s | "
            f"steps/tick: {self.last_solver_steps} | backlog: {self.sim_time_backlog / 3600.0:.2f} h"
        )
        self.fluid_label.setText(
            f"{fluid_description} | density: {status['rho']:.0f} kg/m^3 | cp: {status['cp']:.0f} J/kg-K"
        )
        self.tank_label.setText(
            f"Surface tank temperature: {status['tank_temp']:.1f} degC | active tank: {status['tank_volume_bbl']:.1f} bbl"
        )
        if status["wellbore_circulation_time_hr"] is None:
            circulation_text = (
                f"Wellbore volume: {status['wellbore_volume_bbl']:.1f} bbl | "
                f"System volume: {status['system_volume_bbl']:.1f} bbl | thermal soak evolving"
            )
        else:
            circulation_text = (
                f"Wellbore volume: {status['wellbore_volume_bbl']:.1f} bbl | "
                f"System volume: {status['system_volume_bbl']:.1f} bbl | "
                f"wellbore circulation: {status['wellbore_circulation_time_hr']:.2f} h | "
                f"tank turnover: {status['tank_turnover_time_hr']:.2f} h"
            )
        self.circulation_label.setText(circulation_text)
        self.inlet_label.setText(f"Surface inlet temperature: {status['surface_in_temp']:.1f} degC")
        self.return_label.setText(f"Annulus return temperature: {status['return_temp']:.1f} degC")
        self.bit_label.setText(f"Bit crossover temperature: {status['bit_temp']:.1f} degC")
        self.area_label.setText(
            f"Pipe area: {status['pipe_area_cm2']:.1f} cm^2 | "
            f"Cased annulus: {status['cased_annulus_area_cm2']:.1f} cm^2 | "
            f"Open-hole annulus: {status['open_hole_annulus_area_cm2']:.1f} cm^2"
        )
        self.velocity_label.setText(
            f"Pipe velocity: {status['v_pipe']:.2f} m/s | Annulus velocity cased/open: "
            f"{fmt_optional(status['v_ann_cased'], 2)} / {fmt_optional(status['v_ann_open'], 2)} m/s"
        )
        self.transfer_label.setText(
            f"Production cement top: {status['cement_top_depth']:.0f} m TVD | "
            f"Production shoe: {status['casing_shoe_depth']:.0f} m TVD | TD: {status['td']:.0f} m TVD | "
            f"U(pipe-annulus) cased/open: {fmt_optional(status['u_pipe_cased'], 1)} / "
            f"{fmt_optional(status['u_pipe_open'], 1)} W/m^2-K | "
            f"U(annulus-formation) water/cement/open: {fmt_optional(status['u_form_water_cased'], 1)} / "
            f"{fmt_optional(status['u_form_cemented_cased'], 1)} / {fmt_optional(status['u_form_open'], 1)} W/m^2-K | "
            f"R_total water/cement/open: {fmt_optional(status['r_form_water_cased'], 4)} / "
            f"{fmt_optional(status['r_form_cemented_cased'], 4)} / {fmt_optional(status['r_form_open'], 4)} K m/W"
        )
        self.config_label.setText(
            f"Thermal config: steel {self.thermal_config.steel_k:.1f}, cement {self.thermal_config.cement_k:.2f}, "
            f"water gap {self.thermal_config.water_gap_k:.2f}, rock {self.thermal_config.rock_k:.2f} W/m-K | "
            f"cased/open rock depth: {self.thermal_config.rock_radial_depth_cased:.2f} / "
            f"{self.thermal_config.rock_radial_depth_open:.2f} m | "
            f"production cement sheath: {status['cement_thickness_mm']:.1f} mm radial"
        )
        self.update_plot()

    def update_plot(self):
        construction = self.engine.construction
        if construction is None:
            return

        draw_well_schematic(self.ax_diagram, construction, self.well_diagram_x_scale)

        self.line_geo.set_xdata(self.engine.T_geo)
        self.line_geo.set_ydata(self.engine.z)
        self.line_pipe.set_xdata(self.engine.T_pipe)
        self.line_pipe.set_ydata(self.engine.z)
        self.line_ann.set_xdata(self.engine.T_annulus)
        self.line_ann.set_ydata(self.engine.z)

        production = construction.production_casing
        self.casing_shoe_line.set_ydata([production.shoe_depth_m, production.shoe_depth_m])
        self.casing_shoe_label.set_position((0.98, production.shoe_depth_m))
        self.cement_top_line.set_ydata([production.cement_top_m, production.cement_top_m])
        self.cement_top_label.set_position((0.98, production.cement_top_m))

        x_min = min(
            np.min(self.engine.T_geo),
            np.min(self.engine.T_pipe),
            np.min(self.engine.T_annulus),
            self.engine.T_tank,
        )
        x_max = max(
            np.max(self.engine.T_geo),
            np.max(self.engine.T_pipe),
            np.max(self.engine.T_annulus),
            self.engine.T_tank,
        )
        pad = max(10.0, 0.1 * (x_max - x_min + 1.0))
        self.ax_profile.set_xlim(x_min - pad, x_max + pad)
        self.ax_profile.set_ylim(construction.total_depth_m, 0.0)

        history_time = self.history_data["time_h"]
        history_visibility = {
            "surface_in": self.history_surface_in_check.isChecked(),
            "surface_out": self.history_surface_out_check.isChecked(),
            "tank": self.history_tank_check.isChecked(),
            "bit": self.history_bit_check.isChecked(),
        }
        visible_history_values = []
        for key, line in self.history_lines.items():
            line.set_xdata(history_time)
            line.set_ydata(self.history_data[key])
            line.set_visible(history_visibility[key])
            if history_visibility[key]:
                visible_history_values.extend(self.history_data[key])

        if history_time:
            max_time = max(history_time)
            self.ax_history.set_xlim(0.0, max(1.0, max_time * 1.05))
        else:
            self.ax_history.set_xlim(0.0, 1.0)

        if visible_history_values:
            y_min = min(visible_history_values)
            y_max = max(visible_history_values)
            y_pad = max(5.0, 0.10 * (y_max - y_min + 1.0))
            self.ax_history.set_ylim(y_min - y_pad, y_max + y_pad)
        else:
            self.ax_history.set_ylim(0.0, 100.0)

        self.update_axis_legend(self.ax_profile)
        self.update_axis_legend(self.ax_history)
        self.canvas.draw_idle()

    def update_simulation(self):
        if not self.has_started:
            return

        now = time.perf_counter()
        if self.last_wall_time is None:
            self.sync_wall_clock()
            return

        wall_dt = min(max(now - self.last_wall_time, 0.0), 0.25)
        self.last_wall_time = now

        remaining = wall_dt * self.sim_hours_per_second * 3600.0 + self.sim_time_backlog
        steps = 0
        last_dt = 0.0

        while remaining > 1e-9 and steps < self.max_solver_steps_per_tick:
            transport = self.engine.get_transport_terms()
            stable_dt = self.engine.estimate_stable_timestep(transport)
            dt = min(remaining, self.max_internal_dt, stable_dt)
            if dt <= 1e-9:
                break
            self.engine.step(dt)
            remaining -= dt
            last_dt = dt
            steps += 1

        backlog_cap = max(self.sim_hours_per_second * 3600.0, 6.0 * 3600.0)
        self.sim_time_backlog = min(remaining, backlog_cap)
        self.last_internal_dt = last_dt
        self.last_solver_steps = steps
        self.last_advanced_seconds = wall_dt * self.sim_hours_per_second * 3600.0 - remaining
        self.refresh_view()
