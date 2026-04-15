from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from welltempsim.config_loader import load_geometry_catalog, load_thermal_model_config
from welltempsim.domain import CasingString, OpenHoleSection, WellConstruction
from welltempsim.simulation.engine import WellboreSimulationEngine


def build_default_construction():
    geometry_catalog = load_geometry_catalog(REPO_ROOT / "config")
    thermal_config = load_thermal_model_config(REPO_ROOT / "config")
    production = geometry_catalog.casing_by_name(geometry_catalog.default_casing_name)
    drill_pipe = geometry_catalog.drill_pipe_by_name(geometry_catalog.default_drill_pipe_name)
    bit = geometry_catalog.bit_by_name(geometry_catalog.default_bit_name)

    casing_strings = list(geometry_catalog.upper_casing_program)
    casing_strings.append(
        CasingString(
            name="Production casing",
            tubular=production,
            shoe_depth_m=thermal_config.defaults.casing_shoe_m_tvd,
            cement_top_m=thermal_config.defaults.cement_top_m_tvd,
            role="production",
        )
    )
    construction = WellConstruction(
        casing_strings=tuple(sorted(casing_strings, key=lambda item: item.shoe_depth_m)),
        open_hole=OpenHoleSection(
            name="Open hole",
            diameter_in=bit.diameter_in,
            top_depth_m=thermal_config.defaults.casing_shoe_m_tvd,
            bottom_depth_m=thermal_config.defaults.td_m_tvd,
        ),
        drill_pipe=drill_pipe,
    )
    return geometry_catalog, thermal_config, construction


def test_config_loading_defaults():
    geometry_catalog, thermal_config, construction = build_default_construction()

    assert geometry_catalog.default_drill_pipe_name == "4 in, 12.9 lb/ft"
    assert geometry_catalog.default_casing_name == "7 5/8 in, 29.7 lb/ft"
    assert geometry_catalog.default_bit_name == "6 3/4 in"
    assert thermal_config.defaults.td_m_tvd == 5100.0
    assert thermal_config.defaults.casing_shoe_m_tvd == 4200.0
    assert thermal_config.defaults.cement_top_m_tvd == 3200.0
    assert len(construction.casing_strings) == 4
    assert construction.validate() == []


def test_engine_builds_and_steps():
    _, thermal_config, construction = build_default_construction()
    engine = WellboreSimulationEngine(thermal_config)
    engine.set_construction(construction)
    engine.set_well_profile(
        thermal_config.defaults.surface_temp_degc,
        thermal_config.defaults.geothermal_gradient_degc_per_m,
    )
    engine.set_operating_conditions(
        flow_rate=thermal_config.defaults.flow_rate_m3s,
        tank_volume_bbl=thermal_config.defaults.active_tank_bbl,
        mud_type="SBM",
        sbm_water_fraction=0.30,
    )
    engine.reset_state()
    initial_pipe = np.copy(engine.T_pipe)
    initial_annulus = np.copy(engine.T_annulus)

    engine.step(30.0)
    status = engine.get_status()

    assert engine.elapsed_time > 0.0
    assert engine.geometry_profile is not None
    assert not np.allclose(initial_pipe, engine.T_pipe)
    assert not np.allclose(initial_annulus, engine.T_annulus)
    assert status["td"] == thermal_config.defaults.td_m_tvd
    assert status["tank_volume_bbl"] == thermal_config.defaults.active_tank_bbl
    assert status["u_form_open"] is not None
