import math
import os
import sys
import time

import numpy as np
try:
    import yaml
except ImportError:
    yaml = None
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

# Force Matplotlib to use the same Qt binding as the rest of the app.
os.environ.setdefault("QT_API", "pyside6")

import matplotlib

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle


CATALOG_FILENAME = "well_geometry_catalog.yaml"
THERMAL_CONFIG_FILENAME = "thermal_model_config.yaml"
BBL_TO_M3 = 0.158987294928
US_GALLON_TO_M3 = 0.003785411784


def inches_to_m(value_in):
    return float(value_in) * 0.0254


def m_to_inches(value_m):
    return float(value_m) / 0.0254


def bbl_to_m3(value_bbl):
    return float(value_bbl) * BBL_TO_M3


def m3_to_bbl(value_m3):
    return float(value_m3) / BBL_TO_M3


def gpm_to_m3s(value_gpm):
    return float(value_gpm) * US_GALLON_TO_M3 / 60.0


def m3s_to_gpm(value_m3s):
    return float(value_m3s) * 60.0 / US_GALLON_TO_M3


def integrate_trapezoid(y_values, x_values):
    if hasattr(np, "trapezoid"):
        return np.trapezoid(y_values, x_values)
    return np.trapz(y_values, x_values)


def tubular_id_from_od_and_weight(od_in, weight_lbft, steel_density_lbft3=490.0):
    steel_area_ft2 = float(weight_lbft) / steel_density_lbft3
    steel_area_in2 = steel_area_ft2 * 144.0
    id_sq_in2 = float(od_in) ** 2 - 4.0 * steel_area_in2 / math.pi
    if id_sq_in2 <= 0.0:
        raise ValueError("Computed tubular ID is non-physical for the selected OD and weight.")
    return inches_to_m(math.sqrt(id_sq_in2))


def default_geometry_catalog():
    return {
        "defaults": {
            "drill_pipe": '4 in, 12.9 lb/ft',
            "casing": '7 5/8 in, 29.7 lb/ft',
            "bit": '6 3/4 in',
        },
        "drill_pipe": [
            {"name": '4 in, 12.9 lb/ft', "od_in": 4.0, "weight_lbft": 12.9},
            {"name": '4 in, 14.0 lb/ft', "od_in": 4.0, "weight_lbft": 14.0},
            {"name": '5 in, 19.5 lb/ft', "od_in": 5.0, "weight_lbft": 19.5},
        ],
        "casings": [
            {
                "name": '20 in, 94.0 lb/ft',
                "od_in": 20.0,
                "weight_lbft": 94.0,
                "hole_diameter_in": 26.0,
            },
            {
                "name": '16 in, 84.0 lb/ft',
                "od_in": 16.0,
                "weight_lbft": 84.0,
                "hole_diameter_in": 19.0,
            },
            {
                "name": '10 3/4 in, 55.5 lb/ft',
                "od_in": 10.75,
                "weight_lbft": 55.5,
                "hole_diameter_in": 13.5,
            },
            {
                "name": '7 5/8 in, 26.4 lb/ft',
                "od_in": 7.625,
                "weight_lbft": 26.4,
                "hole_diameter_in": 9.5,
            },
            {
                "name": '7 5/8 in, 29.7 lb/ft',
                "od_in": 7.625,
                "weight_lbft": 29.7,
                "hole_diameter_in": 9.5,
            },
            {
                "name": '7 5/8 in, 33.7 lb/ft',
                "od_in": 7.625,
                "weight_lbft": 33.7,
                "hole_diameter_in": 9.5,
            },
        ],
        "bit_sizes": [
            {"name": '6 3/4 in', "diameter_in": 6.75},
            {"name": '6 1/4 in', "diameter_in": 6.25},
            {"name": '6 1/8 in', "diameter_in": 6.125},
        ],
        "well_construction": [
            {
                "name": "Surface casing",
                "casing_name": '20 in, 94.0 lb/ft',
                "shoe_depth_m": 300.0,
                "cement_top_m": 0.0,
                "hole_diameter_in": 26.0,
            },
            {
                "name": "Intermediate 1",
                "casing_name": '16 in, 84.0 lb/ft',
                "shoe_depth_m": 1000.0,
                "cement_top_m": 0.0,
                "hole_diameter_in": 19.0,
            },
            {
                "name": "Intermediate 2",
                "casing_name": '10 3/4 in, 55.5 lb/ft',
                "shoe_depth_m": 3190.0,
                "cement_top_m": 2800.0,
                "hole_diameter_in": 13.5,
            },
        ],
    }


def load_geometry_catalog(base_dir):
    catalog_path = os.path.join(base_dir, CATALOG_FILENAME)
    if yaml is not None and os.path.exists(catalog_path):
        with open(catalog_path, "r", encoding="utf-8") as handle:
            raw_catalog = yaml.safe_load(handle) or {}
    else:
        raw_catalog = default_geometry_catalog()

    defaults = raw_catalog.get("defaults", {})
    drill_pipe = []
    for entry in raw_catalog.get("drill_pipe", []):
        try:
            drill_pipe.append(
                {
                    "name": str(entry["name"]),
                    "od_in": float(entry["od_in"]),
                    "weight_lbft": float(entry["weight_lbft"]),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue

    casings = []
    for entry in raw_catalog.get("casings", []):
        try:
            casings.append(
                {
                    "name": str(entry["name"]),
                    "od_in": float(entry["od_in"]),
                    "weight_lbft": float(entry["weight_lbft"]),
                    "hole_diameter_in": float(entry.get("hole_diameter_in", 9.5)),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue

    bit_sizes = []
    for entry in raw_catalog.get("bit_sizes", []):
        try:
            bit_sizes.append(
                {
                    "name": str(entry["name"]),
                    "diameter_in": float(entry["diameter_in"]),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue

    casing_lookup = {entry["name"]: entry for entry in casings}
    well_construction = []
    for entry in raw_catalog.get("well_construction", []):
        try:
            casing_name = str(entry.get("casing_name", ""))
            casing_entry = casing_lookup.get(casing_name)
            if casing_entry is None:
                od_in = float(entry["od_in"])
                weight_lbft = float(entry["weight_lbft"])
            else:
                od_in = casing_entry["od_in"]
                weight_lbft = casing_entry["weight_lbft"]
            well_construction.append(
                {
                    "name": str(entry["name"]),
                    "casing_name": casing_name or f'{od_in:g} in, {weight_lbft:g} lb/ft',
                    "od_in": float(od_in),
                    "weight_lbft": float(weight_lbft),
                    "hole_diameter_in": float(
                        entry.get(
                            "hole_diameter_in",
                            casing_entry["hole_diameter_in"] if casing_entry is not None else od_in,
                        )
                    ),
                    "shoe_depth_m": float(entry["shoe_depth_m"]),
                    "cement_top_m": float(entry.get("cement_top_m", 0.0)),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue

    if not drill_pipe or not casings or not bit_sizes:
        fallback = default_geometry_catalog()
        drill_pipe = fallback["drill_pipe"]
        casings = fallback["casings"]
        bit_sizes = fallback["bit_sizes"]
        defaults = fallback["defaults"]
        well_construction = fallback["well_construction"]

    if not well_construction:
        well_construction = default_geometry_catalog()["well_construction"]

    default_drill_pipe = defaults.get("drill_pipe", drill_pipe[0]["name"])
    default_casing = defaults.get("casing", casings[0]["name"])
    default_bit = defaults.get("bit", bit_sizes[0]["name"])

    return {
        "path": catalog_path,
        "drill_pipe": drill_pipe,
        "casings": casings,
        "bit_sizes": bit_sizes,
        "well_construction": well_construction,
        "default_drill_pipe": default_drill_pipe,
        "default_casing": default_casing,
        "default_bit": default_bit,
    }


def default_thermal_model_config():
    return {
        "heat_transfer": {
            "steel_k_w_per_mk": 45.0,
            "cement_k_w_per_mk": 1.5,
            "water_gap_k_w_per_mk": 0.60,
            "rock_k_w_per_mk": 2.5,
            "rock_radial_depth_cased_m": 1.0,
            "rock_radial_depth_open_m": 10.0,
            "open_hole_roughness_factor": 1.20,
        },
        "surface_system": {
            "tank_ua_w_per_k": 1800.0,
        },
        "well_defaults": {
            "surface_temp_degc": 15.0,
            "geothermal_gradient_degc_per_100m": 2.7,
            "td_m_tvd": 5100.0,
            "casing_shoe_m_tvd": 4200.0,
            "cement_top_m_tvd": 3200.0,
            "flow_rate_us_gpm": 275.0,
            "active_tank_bbl": m3_to_bbl(50.0),
        },
    }


def load_thermal_model_config(base_dir):
    config_path = os.path.join(base_dir, THERMAL_CONFIG_FILENAME)
    defaults = default_thermal_model_config()

    if yaml is not None and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as handle:
            raw_config = yaml.safe_load(handle) or {}
    else:
        raw_config = defaults

    heat_transfer = raw_config.get("heat_transfer", {})
    surface_system = raw_config.get("surface_system", {})
    well_defaults = raw_config.get("well_defaults", {})

    def numeric_value(source, key, default_value, minimum=None):
        try:
            value = float(source.get(key, default_value))
        except (TypeError, ValueError):
            value = float(default_value)
        if minimum is not None:
            value = max(minimum, value)
        return value

    return {
        "path": config_path,
        "steel_k": numeric_value(
            heat_transfer, "steel_k_w_per_mk", defaults["heat_transfer"]["steel_k_w_per_mk"], 0.1
        ),
        "cement_k": numeric_value(
            heat_transfer, "cement_k_w_per_mk", defaults["heat_transfer"]["cement_k_w_per_mk"], 0.05
        ),
        "water_gap_k": numeric_value(
            heat_transfer,
            "water_gap_k_w_per_mk",
            defaults["heat_transfer"]["water_gap_k_w_per_mk"],
            0.05,
        ),
        "rock_k": numeric_value(
            heat_transfer, "rock_k_w_per_mk", defaults["heat_transfer"]["rock_k_w_per_mk"], 0.05
        ),
        "rock_radial_depth_cased": numeric_value(
            heat_transfer,
            "rock_radial_depth_cased_m",
            defaults["heat_transfer"]["rock_radial_depth_cased_m"],
            0.05,
        ),
        "rock_radial_depth_open": numeric_value(
            heat_transfer,
            "rock_radial_depth_open_m",
            defaults["heat_transfer"]["rock_radial_depth_open_m"],
            0.05,
        ),
        "open_hole_roughness_factor": numeric_value(
            heat_transfer,
            "open_hole_roughness_factor",
            defaults["heat_transfer"]["open_hole_roughness_factor"],
            0.5,
        ),
        "tank_ua": numeric_value(
            surface_system, "tank_ua_w_per_k", defaults["surface_system"]["tank_ua_w_per_k"], 0.0
        ),
        "default_surface_temp": numeric_value(
            well_defaults,
            "surface_temp_degc",
            defaults["well_defaults"]["surface_temp_degc"],
        ),
        "default_geo_gradient": numeric_value(
            well_defaults,
            "geothermal_gradient_degc_per_100m",
            defaults["well_defaults"]["geothermal_gradient_degc_per_100m"],
            0.0,
        )
        / 100.0,
        "default_depth_total": numeric_value(
            well_defaults,
            "td_m_tvd",
            defaults["well_defaults"]["td_m_tvd"],
            100.0,
        ),
        "default_casing_shoe_depth": numeric_value(
            well_defaults,
            "casing_shoe_m_tvd",
            defaults["well_defaults"]["casing_shoe_m_tvd"],
            0.0,
        ),
        "default_cement_top_depth": numeric_value(
            well_defaults,
            "cement_top_m_tvd",
            defaults["well_defaults"]["cement_top_m_tvd"],
            0.0,
        ),
        "default_flow_rate": gpm_to_m3s(
            numeric_value(
                well_defaults,
                "flow_rate_us_gpm",
                defaults["well_defaults"]["flow_rate_us_gpm"],
                0.0,
            )
        ),
        "default_tank_volume_bbl": numeric_value(
            well_defaults,
            "active_tank_bbl",
            defaults["well_defaults"]["active_tank_bbl"],
            1.0,
        ),
    }


class WellboreSimulationEngine:
    def __init__(self):
        self.depth_total = 5100.0
        self.casing_shoe_depth = 4200.0
        self.cement_top_depth = 3200.0
        self.nodes = 0
        self.z = np.array([])
        self.dz = 1.0

        self.surface_temp = 15.0
        self.geo_gradient = 2.7 / 100.0
        self.target_node_spacing = 30.0
        self.tank_volume_bbl = m3_to_bbl(50.0)
        self.tank_volume = bbl_to_m3(self.tank_volume_bbl)
        thermal_defaults = default_thermal_model_config()
        self.tank_ua = thermal_defaults["surface_system"]["tank_ua_w_per_k"]
        self.steel_k = thermal_defaults["heat_transfer"]["steel_k_w_per_mk"]
        self.cement_k = thermal_defaults["heat_transfer"]["cement_k_w_per_mk"]
        self.water_gap_k = thermal_defaults["heat_transfer"]["water_gap_k_w_per_mk"]
        self.rock_k = thermal_defaults["heat_transfer"]["rock_k_w_per_mk"]
        self.rock_radial_depth_open = thermal_defaults["heat_transfer"][
            "rock_radial_depth_open_m"
        ]
        self.rock_radial_depth_cased = thermal_defaults["heat_transfer"][
            "rock_radial_depth_cased_m"
        ]
        self.open_hole_roughness_factor = thermal_defaults["heat_transfer"][
            "open_hole_roughness_factor"
        ]

        self.pipe_od = inches_to_m(4.0)
        self.pipe_id = tubular_id_from_od_and_weight(4.0, 12.9)
        self.casing_od = inches_to_m(7.625)
        self.casing_id = tubular_id_from_od_and_weight(7.625, 29.7)
        self.cased_hole_diameter = inches_to_m(9.5)
        self.cement_sheath_thickness = (
            self.cased_hole_diameter - self.casing_od
        ) / 2.0
        self.open_hole_id = inches_to_m(6.75)
        self.flow_rate = gpm_to_m3s(275.0)
        self.cooling_power = 0.0
        self.mud_type = "SBM"
        self.sbm_water_fraction = 0.30
        self.pumps_on = True
        self.elapsed_time = 0.0
        self.last_transport = {}

        self.set_well_profile(
            self.surface_temp,
            self.geo_gradient,
            self.depth_total,
            self.casing_shoe_depth,
            self.cement_top_depth,
        )
        self.set_geometry(
            self.pipe_od,
            self.pipe_id,
            self.casing_od,
            self.casing_id,
            self.cased_hole_diameter,
            self.open_hole_id,
        )
        self.reset_state()

    def apply_thermal_model_config(self, config):
        self.tank_ua = max(0.0, float(config["tank_ua"]))
        self.steel_k = max(0.1, float(config["steel_k"]))
        self.cement_k = max(0.05, float(config["cement_k"]))
        self.water_gap_k = max(0.05, float(config["water_gap_k"]))
        self.rock_k = max(0.05, float(config["rock_k"]))
        self.rock_radial_depth_cased = max(0.05, float(config["rock_radial_depth_cased"]))
        self.rock_radial_depth_open = max(0.05, float(config["rock_radial_depth_open"]))
        self.open_hole_roughness_factor = max(
            0.5, float(config["open_hole_roughness_factor"])
        )

    def apply_startup_defaults(self, config):
        self.set_well_profile(
            config["default_surface_temp"],
            config["default_geo_gradient"],
            config["default_depth_total"],
            config["default_casing_shoe_depth"],
            config["default_cement_top_depth"],
        )
        self.set_operating_conditions(
            flow_rate=config["default_flow_rate"],
            tank_volume_bbl=config["default_tank_volume_bbl"],
        )
        self.reset_state()

    @staticmethod
    def validate_well_profile_values(
        surface_temp,
        geo_gradient,
        depth_total,
        casing_shoe_depth,
        cement_top_depth,
    ):
        if depth_total <= 0.0:
            return "TD must be positive."
        if geo_gradient < 0.0:
            return "Geothermal gradient cannot be negative."
        if depth_total < 100.0:
            return "TD is too small for this model."
        if casing_shoe_depth < 0.0:
            return "Casing shoe cannot be negative."
        if casing_shoe_depth >= depth_total:
            return "Casing shoe must be shallower than TD."
        if cement_top_depth < 0.0:
            return "Cement top cannot be negative."
        if cement_top_depth > casing_shoe_depth:
            return "Cement top must be shallower than or equal to the casing shoe."
        return ""

    def set_well_profile(
        self,
        surface_temp,
        geo_gradient,
        depth_total,
        casing_shoe_depth,
        cement_top_depth,
    ):
        error = self.validate_well_profile_values(
            surface_temp, geo_gradient, depth_total, casing_shoe_depth, cement_top_depth
        )
        if error:
            raise ValueError(error)

        self.surface_temp = surface_temp
        self.geo_gradient = geo_gradient
        self.depth_total = depth_total
        self.casing_shoe_depth = casing_shoe_depth
        self.cement_top_depth = cement_top_depth

        self.nodes = max(80, int(round(self.depth_total / self.target_node_spacing)) + 1)
        self.z = np.linspace(0.0, self.depth_total, self.nodes)
        self.dz = self.z[1] - self.z[0]
        if (
            hasattr(self, "pipe_od")
            and hasattr(self, "open_hole_id")
            and hasattr(self, "area_pipe")
        ):
            self.update_depth_dependent_geometry()

    @staticmethod
    def validate_geometry_values(
        pipe_od,
        pipe_id,
        casing_od,
        casing_id,
        cased_hole_diameter,
        open_hole_id,
    ):
        if (
            pipe_od <= 0.0
            or pipe_id <= 0.0
            or casing_od <= 0.0
            or casing_id <= 0.0
            or cased_hole_diameter <= 0.0
            or open_hole_id <= 0.0
        ):
            return "All geometry values must be positive."
        if pipe_id >= pipe_od:
            return "Pipe ID must be smaller than pipe OD."
        if casing_id >= casing_od:
            return "Casing ID must be smaller than casing OD."
        if cased_hole_diameter <= casing_od:
            return "Cased hole diameter must be larger than casing OD."
        if casing_id <= pipe_od:
            return "Casing ID must be larger than pipe OD."
        if open_hole_id <= pipe_od:
            return "Open hole ID must be larger than pipe OD."
        if open_hole_id > casing_id:
            return "Open hole ID should not exceed casing ID."

        area_pipe = math.pi * pipe_id**2 / 4.0
        area_annulus = math.pi * (casing_id**2 - pipe_od**2) / 4.0
        area_open_hole = math.pi * (open_hole_id**2 - pipe_od**2) / 4.0

        if area_pipe <= 1e-5:
            return "Pipe flow area is too small."
        if area_annulus <= 1e-5:
            return "Cased-hole annulus area is too small."
        if area_open_hole <= 1e-5:
            return "Open-hole annulus area is too small."
        return ""

    def set_geometry(
        self,
        pipe_od,
        pipe_id,
        casing_od,
        casing_id,
        cased_hole_diameter,
        open_hole_id,
    ):
        error = self.validate_geometry_values(
            pipe_od, pipe_id, casing_od, casing_id, cased_hole_diameter, open_hole_id
        )
        if error:
            raise ValueError(error)

        self.pipe_od = pipe_od
        self.pipe_id = pipe_id
        self.casing_od = casing_od
        self.casing_id = casing_id
        self.cased_hole_diameter = cased_hole_diameter
        self.cement_sheath_thickness = (
            self.cased_hole_diameter - self.casing_od
        ) / 2.0
        self.open_hole_id = open_hole_id

        self.area_pipe = math.pi * self.pipe_id**2 / 4.0
        self.pipe_perimeter = math.pi * self.pipe_od
        self.update_depth_dependent_geometry()

    def update_depth_dependent_geometry(self):
        self.is_cased_section = self.z <= self.casing_shoe_depth
        self.is_cemented_cased_section = self.is_cased_section & (
            self.z >= self.cement_top_depth
        )
        self.is_water_filled_cased_section = self.is_cased_section & (
            self.z < self.cement_top_depth
        )
        self.is_open_hole_section = ~self.is_cased_section
        self.section_id = np.where(
            self.is_cased_section, self.casing_id, self.open_hole_id
        )
        self.section_outer_radius = np.where(
            self.is_cased_section, self.casing_od / 2.0, self.open_hole_id / 2.0
        )
        self.area_annulus = math.pi * (self.section_id**2 - self.pipe_od**2) / 4.0
        self.section_perimeter = math.pi * self.section_id
        self.annulus_hydraulic_diameter = self.section_id - self.pipe_od

        self.cased_annulus_area = math.pi * (self.casing_id**2 - self.pipe_od**2) / 4.0
        self.open_hole_annulus_area = (
            math.pi * (self.open_hole_id**2 - self.pipe_od**2) / 4.0
        )
        self.pipe_volume_m3 = self.area_pipe * self.depth_total
        self.annulus_volume_m3 = float(integrate_trapezoid(self.area_annulus, self.z))
        self.wellbore_volume_m3 = self.pipe_volume_m3 + self.annulus_volume_m3

    def set_operating_conditions(
        self,
        flow_rate=None,
        cooling_power=None,
        tank_volume_bbl=None,
        mud_type=None,
        sbm_water_fraction=None,
    ):
        if flow_rate is not None:
            self.flow_rate = max(0.0, flow_rate)
        if cooling_power is not None:
            self.cooling_power = max(0.0, cooling_power)
        if tank_volume_bbl is not None:
            self.tank_volume_bbl = max(1.0, tank_volume_bbl)
            self.tank_volume = bbl_to_m3(self.tank_volume_bbl)
        if mud_type is not None:
            self.mud_type = mud_type
        if sbm_water_fraction is not None:
            self.sbm_water_fraction = min(0.95, max(0.0, sbm_water_fraction))

    def reset_state(self):
        self.T_geo = self.surface_temp + self.geo_gradient * self.z
        self.T_pipe = np.copy(self.T_geo)
        self.T_annulus = np.copy(self.T_geo)
        self.T_tank = self.surface_temp
        self.elapsed_time = 0.0
        self.last_transport = self.get_transport_terms()

    def get_mud_properties(self, reference_temp):
        temp = float(reference_temp)
        if self.mud_type == "WBM":
            rho_ref = 1200.0
            cp_ref = 3800.0
            thermal_k = 0.58
            mu_ref = 0.035
            expansion = 3.0e-4
            cp_slope = 1.5
            rho = max(700.0, rho_ref * (1.0 - expansion * (temp - 20.0)))
            cp = max(1500.0, cp_ref + cp_slope * (temp - 20.0))
            viscosity = max(0.003, mu_ref * math.exp(-0.018 * (temp - 20.0)))
            return rho, cp, thermal_k, viscosity

        water_vol = self.sbm_water_fraction
        oil_vol = 1.0 - water_vol

        rho_water = max(950.0, 998.0 * (1.0 - 2.8e-4 * (temp - 20.0)))
        cp_water = 4180.0
        k_water = 0.60
        mu_water = max(0.00025, 0.0010 * math.exp(-0.025 * (temp - 20.0)))

        # Saraline 185V is represented as a low-viscosity synthetic paraffinic base oil.
        rho_oil = max(650.0, 780.0 * (1.0 - 7.5e-4 * (temp - 20.0)))
        cp_oil = 2000.0 + 2.0 * (temp - 20.0)
        k_oil = 0.13
        mu_oil = max(0.0008, 0.0035 * math.exp(-0.020 * (temp - 20.0)))

        rho = water_vol * rho_water + oil_vol * rho_oil
        water_mass = water_vol * rho_water
        oil_mass = oil_vol * rho_oil
        total_mass = max(water_mass + oil_mass, 1e-9)
        water_mass_fraction = water_mass / total_mass
        oil_mass_fraction = oil_mass / total_mass

        cp = water_mass_fraction * cp_water + oil_mass_fraction * cp_oil
        thermal_k = water_vol * k_water + oil_vol * k_oil
        viscosity = max(
            0.001,
            math.exp(
                water_vol * math.log(max(mu_water, 1e-9))
                + oil_vol * math.log(max(mu_oil, 1e-9))
            ),
        )
        return rho, cp, thermal_k, viscosity

    @staticmethod
    def nusselt_number(reynolds, prandtl):
        reynolds_arr = np.asarray(reynolds, dtype=float)
        prandtl_arr = np.asarray(prandtl, dtype=float)
        result = np.where(
            reynolds_arr < 1.0,
            3.66,
            np.where(
                reynolds_arr < 2300.0,
                4.36,
                0.023 * np.power(reynolds_arr, 0.8) * np.power(prandtl_arr, 0.4),
            ),
        )
        if result.ndim == 0:
            return float(result)
        return result

    def get_transport_terms(self):
        mean_temp = (
            float(np.mean(self.T_pipe))
            + float(np.mean(self.T_annulus))
            + float(self.T_tank)
        ) / 3.0
        rho, cp, thermal_k, viscosity = self.get_mud_properties(mean_temp)

        alpha = thermal_k / max(rho * cp, 1e-9)
        v_pipe = self.flow_rate / self.area_pipe if self.pumps_on and self.flow_rate > 0.0 else 0.0
        if self.pumps_on and self.flow_rate > 0.0:
            v_ann = self.flow_rate / self.area_annulus
        else:
            v_ann = np.zeros_like(self.area_annulus)

        prandtl = max(0.7, cp * viscosity / max(thermal_k, 1e-9))
        re_pipe = rho * v_pipe * self.pipe_id / max(viscosity, 1e-9)
        re_ann = (
            rho * v_ann * self.annulus_hydraulic_diameter / max(viscosity, 1e-9)
        )

        nu_pipe = self.nusselt_number(re_pipe, prandtl)
        nu_ann = self.nusselt_number(re_ann, prandtl)

        h_pipe = max(20.0, nu_pipe * thermal_k / max(self.pipe_id, 1e-9))
        roughness_factor = np.where(
            self.is_cased_section,
            1.0,
            self.open_hole_roughness_factor if self.pumps_on and self.flow_rate > 0.0 else 1.0,
        )
        h_ann = np.maximum(
            10.0,
            roughness_factor
            * nu_ann
            * thermal_k
            / np.maximum(self.annulus_hydraulic_diameter, 1e-9),
        )

        wall_resistance = (
            self.pipe_od * math.log(self.pipe_od / self.pipe_id) / (2.0 * self.steel_k)
        )
        u_pipe = 1.0 / (
            self.pipe_od / (h_pipe * self.pipe_id) + wall_resistance + 1.0 / h_ann
        )

        annulus_wall_radius = self.section_id / 2.0
        casing_outer_radius = np.full_like(self.z, self.casing_od / 2.0)
        cased_hole_outer_radius = np.full_like(self.z, self.cased_hole_diameter / 2.0)
        rock_start_radius = np.where(
            self.is_cased_section,
            cased_hole_outer_radius,
            self.open_hole_id / 2.0,
        )
        rock_far_radius = np.where(
            self.is_cased_section,
            rock_start_radius + self.rock_radial_depth_cased,
            rock_start_radius + self.rock_radial_depth_open,
        )

        r_conv_ann = 1.0 / (h_ann * 2.0 * math.pi * np.maximum(annulus_wall_radius, 1e-9))
        r_cond_steel = np.where(
            self.is_cased_section,
            np.log(np.maximum(casing_outer_radius / np.maximum(annulus_wall_radius, 1e-9), 1.0))
            / (2.0 * math.pi * self.steel_k),
            0.0,
        )
        fill_k = np.where(
            self.is_cemented_cased_section,
            self.cement_k,
            np.where(self.is_water_filled_cased_section, self.water_gap_k, 1.0),
        )
        r_cond_fill = np.where(
            self.is_cased_section,
            np.log(
                np.maximum(
                    cased_hole_outer_radius / np.maximum(casing_outer_radius, 1e-9), 1.0
                )
            )
            / (2.0 * math.pi * np.maximum(fill_k, 1e-9)),
            0.0,
        )
        r_cond_rock = np.log(
            np.maximum(rock_far_radius / np.maximum(rock_start_radius, 1e-9), 1.0)
        ) / (2.0 * math.pi * self.rock_k)
        r_total_form = r_conv_ann + r_cond_steel + r_cond_fill + r_cond_rock
        u_form = 1.0 / (
            r_total_form * 2.0 * math.pi * np.maximum(annulus_wall_radius, 1e-9)
        )

        if self.pumps_on and self.flow_rate > 0.0:
            dispersion_pipe = alpha + 0.05 * v_pipe * self.pipe_id
            dispersion_ann = alpha + 0.05 * v_ann * self.annulus_hydraulic_diameter
        else:
            dispersion_pipe = alpha * 2.0
            dispersion_ann = np.full_like(self.area_annulus, alpha * 2.0)

        return {
            "rho": rho,
            "cp": cp,
            "k": thermal_k,
            "mu": viscosity,
            "alpha": alpha,
            "v_pipe": v_pipe,
            "v_ann": v_ann,
            "u_pipe": u_pipe,
            "u_form": u_form,
            "h_ann": h_ann,
            "r_total_form": r_total_form,
            "r_fill": r_cond_fill,
            "dispersion_pipe": dispersion_pipe,
            "dispersion_ann": dispersion_ann,
        }

    @staticmethod
    def representative_section_value(values, mask):
        values_arr = np.asarray(values, dtype=float)
        mask_arr = np.asarray(mask, dtype=bool)
        if not np.any(mask_arr):
            return None
        return float(np.mean(values_arr[mask_arr]))

    def estimate_stable_timestep(self, transport=None):
        if transport is None:
            transport = self.get_transport_terms()

        max_velocity = max(
            abs(transport["v_pipe"]),
            float(np.max(np.abs(transport["v_ann"]))),
        )
        max_dispersion = max(
            transport["dispersion_pipe"],
            float(np.max(np.asarray(transport["dispersion_ann"]))),
            1e-12,
        )

        if max_velocity > 1e-9:
            dt_adv = 0.45 * self.dz / max_velocity
        else:
            dt_adv = 1.0e9

        dt_diff = 0.20 * self.dz**2 / max_dispersion

        tank_mass = self.tank_volume * transport["rho"]
        mass_flow = transport["rho"] * self.flow_rate if self.pumps_on else 0.0
        tank_response = mass_flow * transport["cp"] + self.tank_ua
        if tank_response > 1e-9:
            dt_tank = 0.20 * tank_mass * transport["cp"] / tank_response
        else:
            dt_tank = 1.0e9

        return max(0.1, min(dt_adv, dt_diff, dt_tank, 300.0))

    def laplacian(self, array, index):
        if index == 0:
            return (array[1] - array[0]) / self.dz**2
        if index == len(array) - 1:
            return (array[-2] - array[-1]) / self.dz**2
        return (array[index + 1] - 2.0 * array[index] + array[index - 1]) / self.dz**2

    def step(self, dt):
        if dt <= 0.0:
            return

        transport = self.get_transport_terms()
        self.last_transport = transport

        rho = transport["rho"]
        cp = transport["cp"]
        v_pipe = transport["v_pipe"]
        v_ann = transport["v_ann"]
        u_pipe = transport["u_pipe"]
        u_form = transport["u_form"]
        dispersion_pipe = transport["dispersion_pipe"]
        dispersion_ann = transport["dispersion_ann"]

        pipe_new = np.copy(self.T_pipe)
        ann_new = np.copy(self.T_annulus)
        mass_flow = rho * self.flow_rate if self.pumps_on else 0.0

        for i in range(self.nodes):
            annulus_area_i = self.area_annulus[i]
            annulus_perimeter_i = self.section_perimeter[i]
            v_ann_i = v_ann[i]
            u_pipe_i = u_pipe[i]
            u_form_i = u_form[i]
            dispersion_ann_i = dispersion_ann[i]

            q_pipe_to_ann = (
                u_pipe_i
                * self.pipe_perimeter
                * (self.T_annulus[i] - self.T_pipe[i])
                / (rho * cp * self.area_pipe)
            )
            q_ann_from_pipe = (
                u_pipe_i
                * self.pipe_perimeter
                * (self.T_pipe[i] - self.T_annulus[i])
                / (rho * cp * annulus_area_i)
            )
            q_ann_from_formation = (
                u_form_i
                * annulus_perimeter_i
                * (self.T_geo[i] - self.T_annulus[i])
                / (rho * cp * annulus_area_i)
            )

            if self.pumps_on and mass_flow > 0.0:
                if i == 0:
                    pipe_new[i] = self.T_tank
                else:
                    adv_pipe = v_pipe * (self.T_pipe[i - 1] - self.T_pipe[i]) / self.dz
                    diff_pipe = dispersion_pipe * self.laplacian(self.T_pipe, i)
                    pipe_new[i] = self.T_pipe[i] + dt * (
                        adv_pipe + diff_pipe + q_pipe_to_ann
                    )

                if i == self.nodes - 1:
                    ann_new[i] = pipe_new[i]
                else:
                    adv_ann = v_ann_i * (self.T_annulus[i + 1] - self.T_annulus[i]) / self.dz
                    diff_ann = dispersion_ann_i * self.laplacian(self.T_annulus, i)
                    ann_new[i] = self.T_annulus[i] + dt * (
                        adv_ann + diff_ann + q_ann_from_pipe + q_ann_from_formation
                    )
            else:
                diff_pipe = dispersion_pipe * self.laplacian(self.T_pipe, i)
                diff_ann = dispersion_ann_i * self.laplacian(self.T_annulus, i)
                pipe_new[i] = self.T_pipe[i] + dt * (diff_pipe + q_pipe_to_ann)
                ann_new[i] = self.T_annulus[i] + dt * (
                    diff_ann + q_ann_from_pipe + q_ann_from_formation
                )

        if self.pumps_on and mass_flow > 0.0:
            ann_new[-1] = pipe_new[-1]

        self.T_pipe = np.clip(pipe_new, -20.0, 250.0)
        self.T_annulus = np.clip(ann_new, -20.0, 250.0)

        tank_mass = self.tank_volume * rho
        heat_from_return = 0.0
        if self.pumps_on and mass_flow > 0.0:
            heat_from_return = mass_flow * cp * (self.T_annulus[0] - self.T_tank)

        ambient_exchange = self.tank_ua * (self.surface_temp - self.T_tank)
        tank_delta = dt * (
            heat_from_return + ambient_exchange - self.cooling_power
        ) / max(tank_mass * cp, 1e-9)
        self.T_tank = float(np.clip(self.T_tank + tank_delta, -10.0, 200.0))
        self.elapsed_time += dt

    def get_status(self):
        self.last_transport = self.get_transport_terms()
        if self.flow_rate > 1e-12 and self.pumps_on:
            wellbore_circulation_time_hr = self.wellbore_volume_m3 / self.flow_rate / 3600.0
            tank_turnover_time_hr = self.tank_volume / self.flow_rate / 3600.0
        else:
            wellbore_circulation_time_hr = None
            tank_turnover_time_hr = None
        return {
            "tank_temp": self.T_tank,
            "surface_in_temp": float(self.T_pipe[0]),
            "return_temp": float(self.T_annulus[0]),
            "bit_temp": float(self.T_pipe[-1]),
            "rho": self.last_transport["rho"],
            "cp": self.last_transport["cp"],
            "tank_volume_bbl": self.tank_volume_bbl,
            "wellbore_volume_bbl": m3_to_bbl(self.wellbore_volume_m3),
            "system_volume_bbl": m3_to_bbl(self.wellbore_volume_m3 + self.tank_volume),
            "wellbore_circulation_time_hr": wellbore_circulation_time_hr,
            "tank_turnover_time_hr": tank_turnover_time_hr,
            "v_pipe": self.last_transport["v_pipe"],
            "v_ann_cased": float(self.last_transport["v_ann"][0]),
            "v_ann_open": float(self.last_transport["v_ann"][-1]),
            "u_pipe_cased": float(self.last_transport["u_pipe"][0]),
            "u_pipe_open": float(self.last_transport["u_pipe"][-1]),
            "u_form_water_cased": self.representative_section_value(
                self.last_transport["u_form"], self.is_water_filled_cased_section
            ),
            "u_form_cemented_cased": self.representative_section_value(
                self.last_transport["u_form"], self.is_cemented_cased_section
            ),
            "u_form_open": self.representative_section_value(
                self.last_transport["u_form"], self.is_open_hole_section
            ),
            "r_form_water_cased": self.representative_section_value(
                self.last_transport["r_total_form"], self.is_water_filled_cased_section
            ),
            "r_form_cemented_cased": self.representative_section_value(
                self.last_transport["r_total_form"], self.is_cemented_cased_section
            ),
            "r_form_open": self.representative_section_value(
                self.last_transport["r_total_form"], self.is_open_hole_section
            ),
            "cement_thickness_mm": self.cement_sheath_thickness * 1000.0,
            "cement_top_depth": self.cement_top_depth,
            "casing_shoe_depth": self.casing_shoe_depth,
            "td": self.depth_total,
        }


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Wellbore Thermal Simulator")
        self.setGeometry(100, 100, 1380, 860)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.geometry_catalog = load_geometry_catalog(self.base_dir)
        self.thermal_model_config = load_thermal_model_config(self.base_dir)
        self.engine = WellboreSimulationEngine()
        self.engine.apply_thermal_model_config(self.thermal_model_config)
        self.engine.apply_startup_defaults(self.thermal_model_config)
        self.ui_interval_ms = 50
        self.sim_hours_per_second = 1.0
        self.max_internal_dt = 30.0
        self.max_solver_steps_per_tick = 400
        self.has_started = False
        self.last_wall_time = None
        self.sim_time_backlog = 0.0
        self.last_internal_dt = 0.0
        self.last_solver_steps = 0
        self.last_advanced_seconds = 0.0
        self.well_diagram_x_scale = 12.0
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

        control_layout.addWidget(self.build_well_profile_group())
        control_layout.addWidget(self.build_geometry_group())
        control_layout.addWidget(self.build_operating_group())
        control_layout.addWidget(self.build_simulation_group())
        control_layout.addWidget(self.build_history_group())
        control_layout.addWidget(self.build_summary_group())
        control_layout.addStretch()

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
        self.init_plot()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_simulation)

        self.apply_user_inputs(reset_state=True)
        self.update_button_text()

    def build_well_profile_group(self):
        group = QGroupBox("Formation And Depth")
        form = QFormLayout()

        self.surface_temp_spin = self.create_spinbox(
            -10.0, 60.0, self.engine.surface_temp, 0.5, decimals=1
        )
        self.gradient_spin = self.create_spinbox(
            0.0, 10.0, self.engine.geo_gradient * 100.0, 0.1, decimals=2
        )
        self.tvd_spin = self.create_spinbox(
            100.0, 12000.0, self.engine.depth_total, 50.0, decimals=0
        )
        self.casing_shoe_spin = self.create_spinbox(
            0.0, 11999.0, self.engine.casing_shoe_depth, 50.0, decimals=0
        )
        self.cement_top_spin = self.create_spinbox(
            0.0, 11999.0, self.engine.cement_top_depth, 50.0, decimals=0
        )

        self.profile_status = QLabel("")
        self.profile_status.setWordWrap(True)

        form.addRow("Surface temp (degC):", self.surface_temp_spin)
        form.addRow("Gradient (degC/100m):", self.gradient_spin)
        form.addRow("TD (m TVD):", self.tvd_spin)
        form.addRow("Casing shoe (m TVD):", self.casing_shoe_spin)
        form.addRow("Cement top (m TVD):", self.cement_top_spin)
        form.addRow("Profile:", self.profile_status)

        group.setLayout(form)

        self.surface_temp_spin.valueChanged.connect(self.apply_user_inputs)
        self.gradient_spin.valueChanged.connect(self.apply_user_inputs)
        self.tvd_spin.valueChanged.connect(self.apply_user_inputs)
        self.casing_shoe_spin.valueChanged.connect(self.apply_user_inputs)
        self.cement_top_spin.valueChanged.connect(self.apply_user_inputs)
        return group

    def build_geometry_group(self):
        group = QGroupBox("Well Geometry")
        form = QFormLayout()

        self.drill_pipe_combo = QComboBox()
        for drill_pipe in self.geometry_catalog["drill_pipe"]:
            self.drill_pipe_combo.addItem(drill_pipe["name"], drill_pipe)
        default_drill_pipe_index = self.drill_pipe_combo.findText(
            self.geometry_catalog["default_drill_pipe"]
        )
        if default_drill_pipe_index >= 0:
            self.drill_pipe_combo.setCurrentIndex(default_drill_pipe_index)

        self.drill_pipe_selection_label = QLabel("")
        self.drill_pipe_selection_label.setWordWrap(True)

        self.casing_combo = QComboBox()
        for casing in self.geometry_catalog["casings"]:
            self.casing_combo.addItem(casing["name"], casing)
        default_casing_index = self.casing_combo.findText(
            self.geometry_catalog["default_casing"]
        )
        if default_casing_index >= 0:
            self.casing_combo.setCurrentIndex(default_casing_index)

        self.bit_combo = QComboBox()
        for bit in self.geometry_catalog["bit_sizes"]:
            self.bit_combo.addItem(bit["name"], bit)
        default_bit_index = self.bit_combo.findText(self.geometry_catalog["default_bit"])
        if default_bit_index >= 0:
            self.bit_combo.setCurrentIndex(default_bit_index)

        self.casing_selection_label = QLabel("")
        self.casing_selection_label.setWordWrap(True)
        self.bit_selection_label = QLabel("")
        self.bit_selection_label.setWordWrap(True)
        self.construction_label = QLabel("")
        self.construction_label.setWordWrap(True)
        self.construction_note_label = QLabel(
            "Well construction below is shown in the schematic, but the thermal solver still "
            "uses only the production string and the current open hole."
        )
        self.construction_note_label.setWordWrap(True)

        form.addRow("Drill pipe:", self.drill_pipe_combo)
        form.addRow("Drill pipe details:", self.drill_pipe_selection_label)
        form.addRow("Casing:", self.casing_combo)
        form.addRow("Casing details:", self.casing_selection_label)
        form.addRow("Bit size:", self.bit_combo)
        form.addRow("Bit details:", self.bit_selection_label)
        form.addRow("Well construction:", self.construction_label)
        form.addRow("Construction note:", self.construction_note_label)

        self.geometry_status = QLabel("")
        form.addRow("Geometry:", self.geometry_status)

        group.setLayout(form)

        self.drill_pipe_combo.currentIndexChanged.connect(self.apply_user_inputs)
        self.casing_combo.currentIndexChanged.connect(self.apply_user_inputs)
        self.bit_combo.currentIndexChanged.connect(self.apply_user_inputs)
        return group

    def build_operating_group(self):
        group = QGroupBox("Fluid And Cooling")
        form = QFormLayout()

        self.mud_combo = QComboBox()
        self.mud_combo.addItem("Water-based mud", "WBM")
        self.mud_combo.addItem("Synthetic-based mud", "SBM")
        self.mud_combo.setCurrentIndex(self.mud_combo.findData("SBM"))

        self.sbm_water_spin = self.create_spinbox(
            0.0, 95.0, self.engine.sbm_water_fraction * 100.0, 1.0
        )
        self.flow_spin = self.create_spinbox(
            0.0, 2000.0, m3s_to_gpm(self.engine.flow_rate), 5.0, decimals=0
        )
        self.tank_volume_spin = self.create_spinbox(
            50.0, 5000.0, self.engine.tank_volume_bbl, 5.0, decimals=1
        )
        self.cooling_spin = self.create_spinbox(
            0.0, 2000.0, self.engine.cooling_power / 1000.0, 10.0
        )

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
        self.run_btn.clicked.connect(self.run_simulation)
        layout.addWidget(self.run_btn)

        timing_form = QFormLayout()
        self.rate_spin = self.create_spinbox(0.01, 240.0, self.sim_hours_per_second, 0.25, decimals=2)
        self.max_dt_spin = self.create_spinbox(1.0, 600.0, self.max_internal_dt, 1.0, decimals=1)
        timing_form.addRow("Rate (h/s):", self.rate_spin)
        timing_form.addRow("Max solver dt (s):", self.max_dt_spin)
        layout.addLayout(timing_form)

        self.mode_btn = QPushButton()
        self.mode_btn.clicked.connect(self.toggle_circulation)
        layout.addWidget(self.mode_btn)

        self.pause_btn = QPushButton()
        self.pause_btn.clicked.connect(self.toggle_timer)
        layout.addWidget(self.pause_btn)

        self.reset_btn = QPushButton("Reset State")
        self.reset_btn.clicked.connect(self.reset_simulation)
        layout.addWidget(self.reset_btn)

        group.setLayout(layout)

        self.rate_spin.valueChanged.connect(self.update_timing_controls)
        self.max_dt_spin.valueChanged.connect(self.update_timing_controls)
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
            row = index // 2
            column = index % 2
            checkbox_grid.addWidget(checkbox, row, column)

        layout.addLayout(checkbox_grid)

        note = QLabel(
            "Surface inlet follows the drill-pipe temperature at the standpipe entry. "
            "During circulation it is usually close to the mixed tank temperature."
        )
        note.setWordWrap(True)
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

    @staticmethod
    def create_spinbox(minimum, maximum, value, step, decimals=1):
        spinbox = QDoubleSpinBox()
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        spinbox.setSingleStep(step)
        spinbox.setDecimals(decimals)
        return spinbox

    def selected_casing(self):
        casing = self.casing_combo.currentData()
        if casing is None:
            casing = self.geometry_catalog["casings"][0]
        return casing

    def selected_drill_pipe(self):
        drill_pipe = self.drill_pipe_combo.currentData()
        if drill_pipe is None:
            drill_pipe = self.geometry_catalog["drill_pipe"][0]
        return drill_pipe

    def selected_bit(self):
        bit = self.bit_combo.currentData()
        if bit is None:
            bit = self.geometry_catalog["bit_sizes"][0]
        return bit

    def build_well_construction_rows(self):
        rows = []
        for item in sorted(
            self.geometry_catalog["well_construction"], key=lambda entry: entry["shoe_depth_m"]
        ):
            casing_id_m = tubular_id_from_od_and_weight(item["od_in"], item["weight_lbft"])
            rows.append(
                {
                    "name": item["name"],
                    "od_in": item["od_in"],
                    "weight_lbft": item["weight_lbft"],
                    "id_in": m_to_inches(casing_id_m),
                    "hole_diameter_in": item["hole_diameter_in"],
                    "shoe_depth_m": item["shoe_depth_m"],
                    "cement_top_m": item["cement_top_m"],
                    "is_production": False,
                }
            )

        casing = self.selected_casing()
        production_id_m = tubular_id_from_od_and_weight(casing["od_in"], casing["weight_lbft"])
        rows.append(
            {
                "name": "Production casing",
                "od_in": casing["od_in"],
                "weight_lbft": casing["weight_lbft"],
                "id_in": m_to_inches(production_id_m),
                "hole_diameter_in": casing.get("hole_diameter_in", 9.5),
                "shoe_depth_m": self.casing_shoe_spin.value(),
                "cement_top_m": self.cement_top_spin.value(),
                "is_production": True,
            }
        )
        return sorted(rows, key=lambda entry: entry["shoe_depth_m"])

    def build_well_construction_text(self):
        lines = []
        for row in self.build_well_construction_rows():
            cement_text = (
                "cement to surface"
                if row["cement_top_m"] <= 0.0
                else f"cement top {row['cement_top_m']:.0f} m"
            )
            role_text = " | thermal string" if row["is_production"] else ""
            lines.append(
                f"{row['name']}: {row['od_in']:.3f} in, {row['weight_lbft']:.1f} lb/ft "
                f"(ID {row['id_in']:.2f} in) in {row['hole_diameter_in']:.2f} in hole | "
                f"shoe {row['shoe_depth_m']:.0f} m | {cement_text}{role_text}"
            )
        return "\n".join(lines)

    def update_timing_controls(self, *_args):
        self.sim_hours_per_second = self.rate_spin.value()
        self.max_internal_dt = self.max_dt_spin.value()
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

    def apply_user_inputs(self, *_args, reset_state=False):
        surface_temp = self.surface_temp_spin.value()
        geo_gradient = self.gradient_spin.value() / 100.0
        depth_total = self.tvd_spin.value()
        casing_shoe_depth = self.casing_shoe_spin.value()
        cement_top_depth = self.cement_top_spin.value()
        drill_pipe = self.selected_drill_pipe()
        pipe_od = inches_to_m(drill_pipe["od_in"])
        pipe_id = tubular_id_from_od_and_weight(
            drill_pipe["od_in"], drill_pipe["weight_lbft"]
        )
        casing = self.selected_casing()
        bit = self.selected_bit()
        casing_od = inches_to_m(casing["od_in"])
        casing_id = tubular_id_from_od_and_weight(casing["od_in"], casing["weight_lbft"])
        cased_hole_diameter = inches_to_m(casing.get("hole_diameter_in", 9.5))
        open_hole_id = inches_to_m(bit["diameter_in"])
        flow_rate = gpm_to_m3s(self.flow_spin.value())
        tank_volume_bbl = self.tank_volume_spin.value()
        cooling_power = self.cooling_spin.value() * 1000.0
        mud_type = self.mud_combo.currentData()
        sbm_water_fraction = self.sbm_water_spin.value() / 100.0

        profile_error = self.engine.validate_well_profile_values(
            surface_temp, geo_gradient, depth_total, casing_shoe_depth, cement_top_depth
        )
        error = self.engine.validate_geometry_values(
            pipe_od,
            pipe_id,
            casing_od,
            casing_id,
            cased_hole_diameter,
            open_hole_id,
        )
        if profile_error or error:
            self.profile_status.setText(profile_error or "Waiting for valid profile input")
            self.profile_status.setStyleSheet(
                "color: #b00020;" if profile_error else "color: #1b5e20;"
            )
            self.geometry_status.setText(error)
            self.geometry_status.setStyleSheet(
                "color: #b00020;" if error else "color: #1b5e20;"
            )
            return False

        restart_needed = (
            reset_state
            or abs(surface_temp - self.engine.surface_temp) > 1e-9
            or abs(geo_gradient - self.engine.geo_gradient) > 1e-9
            or abs(depth_total - self.engine.depth_total) > 1e-9
            or abs(casing_shoe_depth - self.engine.casing_shoe_depth) > 1e-9
            or abs(cement_top_depth - self.engine.cement_top_depth) > 1e-9
            or abs(pipe_od - self.engine.pipe_od) > 1e-9
            or abs(pipe_id - self.engine.pipe_id) > 1e-9
            or abs(casing_od - self.engine.casing_od) > 1e-9
            or abs(casing_id - self.engine.casing_id) > 1e-9
            or abs(cased_hole_diameter - self.engine.cased_hole_diameter) > 1e-9
            or abs(open_hole_id - self.engine.open_hole_id) > 1e-9
            or abs(tank_volume_bbl - self.engine.tank_volume_bbl) > 1e-9
            or mud_type != self.engine.mud_type
            or abs(sbm_water_fraction - self.engine.sbm_water_fraction) > 1e-9
        )

        self.engine.set_well_profile(
            surface_temp, geo_gradient, depth_total, casing_shoe_depth, cement_top_depth
        )
        self.engine.set_geometry(
            pipe_od,
            pipe_id,
            casing_od,
            casing_id,
            cased_hole_diameter,
            open_hole_id,
        )
        self.engine.set_operating_conditions(
            flow_rate=flow_rate,
            tank_volume_bbl=tank_volume_bbl,
            cooling_power=cooling_power,
            mud_type=mud_type,
            sbm_water_fraction=sbm_water_fraction,
        )

        self.profile_status.setText(
            f"Water-filled cased annulus to {self.engine.cement_top_depth:.0f} m TVD, "
            f"cemented to shoe {self.engine.casing_shoe_depth:.0f} m TVD, open hole to "
            f"TD {self.engine.depth_total:.0f} m TVD"
        )
        self.profile_status.setStyleSheet("color: #1b5e20;")
        self.drill_pipe_selection_label.setText(
            f"{drill_pipe['od_in']:.3f} in OD, {drill_pipe['weight_lbft']:.1f} lb/ft -> "
            f"body ID {pipe_id * 1000.0:.1f} mm"
        )
        self.casing_selection_label.setText(
            f"{casing['od_in']:.3f} in OD, {casing['weight_lbft']:.1f} lb/ft -> "
            f"body ID {casing_id * 1000.0:.1f} mm | hole {casing.get('hole_diameter_in', 9.5):.3f} in "
            f"| cement sheath {self.engine.cement_sheath_thickness * 1000.0:.1f} mm radial"
        )
        self.bit_selection_label.setText(
            f"{bit['diameter_in']:.3f} in -> open hole ID {open_hole_id * 1000.0:.1f} mm"
        )
        self.construction_label.setText(self.build_well_construction_text())
        self.geometry_status.setText("Geometry OK")
        self.geometry_status.setStyleSheet("color: #1b5e20;")
        self.sbm_water_spin.setEnabled(mud_type == "SBM")

        if restart_needed:
            self.engine.reset_state()
            self.clear_history()
            self.record_history_point()
            if self.timer.isActive():
                self.sync_wall_clock(reset_backlog=True)

        self.draw_well_diagram()
        self.refresh_view()
        return True

    def run_simulation(self):
        self.engine.pumps_on = True
        if not self.apply_user_inputs(reset_state=True):
            return

        self.timer.stop()
        self.sync_wall_clock(reset_backlog=True)
        self.timer.start(self.ui_interval_ms)
        self.has_started = True
        self.pause_btn.setEnabled(True)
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

    def toggle_timer(self):
        if not self.has_started:
            return
        if self.timer.isActive():
            self.timer.stop()
        else:
            self.sync_wall_clock()
            self.timer.start(self.ui_interval_ms)
        self.update_button_text()
        self.refresh_view()

    def reset_simulation(self):
        self.timer.stop()
        self.has_started = False
        self.engine.pumps_on = True
        self.last_wall_time = None
        self.sim_time_backlog = 0.0
        self.last_internal_dt = 0.0
        self.last_solver_steps = 0
        self.last_advanced_seconds = 0.0
        self.pause_btn.setEnabled(False)
        self.apply_user_inputs(reset_state=True)
        self.update_button_text()

    def update_button_text(self):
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

        if self.timer.isActive():
            self.pause_btn.setText("Pause Simulation")
        else:
            self.pause_btn.setText("Resume Simulation")
        self.pause_btn.setEnabled(self.has_started)

    def clear_history(self):
        for values in self.history_data.values():
            values.clear()

    def record_history_point(self):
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

    def update_axis_legend(self, axis):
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

    def add_centered_rect(self, axis, diameter_in, top_m, bottom_m, **kwargs):
        scaled_width = diameter_in * self.well_diagram_x_scale
        axis.add_patch(
            Rectangle(
                (-scaled_width / 2.0, top_m),
                scaled_width,
                bottom_m - top_m,
                **kwargs,
            )
        )

    def draw_well_diagram(self):
        self.ax_diagram.clear()
        self.ax_diagram.set_title("Well Construction")
        self.ax_diagram.set_ylabel("Depth (m)")
        self.ax_diagram.grid(True, linestyle=":", alpha=0.55)

        construction_rows = self.build_well_construction_rows()
        open_hole_top = self.casing_shoe_spin.value()
        open_hole_bottom = self.tvd_spin.value()
        open_hole_diameter = self.selected_bit()["diameter_in"]

        max_diameter = max(
            [open_hole_diameter]
            + [row["hole_diameter_in"] for row in construction_rows]
            + [row["od_in"] for row in construction_rows]
        )

        fill_segments = []
        hole_segments = []
        casing_segments = []
        labels = []

        for index, row in enumerate(construction_rows):
            outer_row = construction_rows[index - 1] if index > 0 else None
            outer_shoe = outer_row["shoe_depth_m"] if outer_row is not None else 0.0
            outer_boundary_inside = outer_row["id_in"] if outer_row is not None else row["hole_diameter_in"]
            shoe_depth = row["shoe_depth_m"]
            label_top = outer_shoe
            label_bottom = shoe_depth

            casing_segments.append(
                {
                    "top": 0.0,
                    "bottom": shoe_depth,
                    "od_in": row["od_in"],
                    "id_in": row["id_in"],
                    "label_x": max(outer_boundary_inside, row["hole_diameter_in"]) * self.well_diagram_x_scale * 0.55,
                    "label_y": 0.5 * (label_top + label_bottom),
                    "label": f"{row['name']}\n{row['od_in']:.3f} in, {row['weight_lbft']:.1f} lb/ft",
                }
            )

            annulus_segments = []
            if outer_row is None:
                annulus_segments.append((0.0, shoe_depth, row["hole_diameter_in"], True))
            else:
                if outer_shoe > 0.0:
                    annulus_segments.append(
                        (0.0, min(outer_shoe, shoe_depth), outer_row["id_in"], False)
                    )
                if shoe_depth > outer_shoe:
                    annulus_segments.append(
                        (outer_shoe, shoe_depth, row["hole_diameter_in"], True)
                    )

            for seg_top, seg_bottom, outer_diameter_in, is_open_hole in annulus_segments:
                if seg_bottom <= seg_top:
                    continue
                if is_open_hole:
                    hole_segments.append(
                        {"top": seg_top, "bottom": seg_bottom, "diameter_in": outer_diameter_in}
                    )

                cement_top = row["cement_top_m"]
                if cement_top <= seg_top:
                    fill_segments.append(
                        {
                            "top": seg_top,
                            "bottom": seg_bottom,
                            "diameter_in": outer_diameter_in,
                            "kind": "cement",
                        }
                    )
                elif cement_top < seg_bottom:
                    fill_segments.append(
                        {
                            "top": seg_top,
                            "bottom": cement_top,
                            "diameter_in": outer_diameter_in,
                            "kind": "water",
                        }
                    )
                    fill_segments.append(
                        {
                            "top": cement_top,
                            "bottom": seg_bottom,
                            "diameter_in": outer_diameter_in,
                            "kind": "cement",
                        }
                    )
                else:
                    fill_segments.append(
                        {
                            "top": seg_top,
                            "bottom": seg_bottom,
                            "diameter_in": outer_diameter_in,
                            "kind": "water",
                        }
                    )

        if open_hole_bottom > open_hole_top:
            hole_segments.append(
                {"top": open_hole_top, "bottom": open_hole_bottom, "diameter_in": open_hole_diameter}
            )
            labels.append(
                {
                    "x": open_hole_diameter * self.well_diagram_x_scale * 0.60,
                    "y": 0.5 * (open_hole_top + open_hole_bottom),
                    "text": f"Open hole\n{open_hole_diameter:.3f} in bit",
                }
            )

        fill_style = {
            "cement": {"facecolor": "#d7ccc8", "edgecolor": "none", "alpha": 0.90},
            "water": {"facecolor": "#cfe8ff", "edgecolor": "none", "alpha": 0.90},
        }
        for segment in fill_segments:
            self.add_centered_rect(
                self.ax_diagram,
                segment["diameter_in"],
                segment["top"],
                segment["bottom"],
                **fill_style[segment["kind"]],
            )

        for segment in hole_segments:
            self.add_centered_rect(
                self.ax_diagram,
                segment["diameter_in"],
                segment["top"],
                segment["bottom"],
                fill=False,
                linestyle=":",
                linewidth=1.0,
                edgecolor="#424242",
            )

        for segment in casing_segments:
            self.add_centered_rect(
                self.ax_diagram,
                segment["od_in"],
                segment["top"],
                segment["bottom"],
                fill=True,
                facecolor="white",
                edgecolor="black",
                linewidth=1.4,
            )
            self.add_centered_rect(
                self.ax_diagram,
                segment["id_in"],
                segment["top"],
                segment["bottom"],
                fill=False,
                linestyle="--",
                linewidth=0.9,
                edgecolor="#607d8b",
            )
            labels.append(
                {
                    "x": segment["label_x"],
                    "y": segment["label_y"],
                    "text": segment["label"],
                }
            )

        for label in labels:
            self.ax_diagram.text(
                label["x"],
                label["y"],
                label["text"],
                fontsize=7.5,
                va="center",
                ha="left",
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.2},
            )

        self.ax_diagram.set_ylim(self.engine.depth_total, 0.0)
        x_limit = 20.0 * self.well_diagram_x_scale
        self.ax_diagram.set_xlim(-x_limit, x_limit)
        ticks = np.arange(-20.0, 20.1, 5.0) * self.well_diagram_x_scale
        self.ax_diagram.set_xticks(ticks)
        self.ax_diagram.set_xticklabels([f"{abs(tick) / self.well_diagram_x_scale:.1f}" for tick in ticks])
        self.ax_diagram.set_xlabel("Diameter (in)")

    def init_plot(self):
        self.draw_well_diagram()
        self.ax_profile.clear()
        self.ax_profile.set_title("Wellbore Temperature Profile")
        self.ax_profile.set_xlabel("Temperature (degC)")
        self.ax_profile.set_ylabel("")
        self.ax_profile.invert_yaxis()
        self.ax_profile.grid(True, linestyle="--", alpha=0.6)
        self.ax_profile.tick_params(axis="y", left=False, labelleft=False)

        self.line_geo, = self.ax_profile.plot(
            self.engine.T_geo, self.engine.z, "k--", label="Geothermal"
        )
        self.line_pipe, = self.ax_profile.plot(
            self.engine.T_pipe, self.engine.z, "b-", label="Drill pipe"
        )
        self.line_ann, = self.ax_profile.plot(
            self.engine.T_annulus, self.engine.z, "r-", label="Annulus"
        )
        self.casing_shoe_line = self.ax_profile.axhline(
            self.engine.casing_shoe_depth,
            color="orange",
            linestyle="--",
            linewidth=1.5,
            label="Casing shoe",
        )
        self.casing_shoe_label = self.ax_profile.text(
            0.98,
            self.engine.casing_shoe_depth,
            "Casing shoe",
            color="orange",
            ha="right",
            va="bottom",
            transform=self.ax_profile.get_yaxis_transform(),
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 1.5},
        )
        self.cement_top_line = self.ax_profile.axhline(
            self.engine.cement_top_depth,
            color="#00897b",
            linestyle="--",
            linewidth=1.5,
            label="Cement top",
        )
        self.cement_top_label = self.ax_profile.text(
            0.98,
            self.engine.cement_top_depth,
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

    def refresh_view(self, *_args):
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
        self.time_label.setText(
            f"Simulated time: {self.engine.elapsed_time / 3600.0:.2f} h"
        )
        self.rate_label.setText(
            f"Rate: {self.sim_hours_per_second:.2f} h/s | "
            f"last solver dt: {self.last_internal_dt:.1f} s | "
            f"steps/tick: {self.last_solver_steps} | "
            f"backlog: {self.sim_time_backlog / 3600.0:.2f} h"
        )
        self.fluid_label.setText(
            f"{fluid_description} | density: {status['rho']:.0f} kg/m^3 | "
            f"cp: {status['cp']:.0f} J/kg-K"
        )
        self.tank_label.setText(
            f"Surface tank temperature: {status['tank_temp']:.1f} degC | "
            f"active tank: {status['tank_volume_bbl']:.1f} bbl"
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
        self.inlet_label.setText(
            f"Surface inlet temperature: {status['surface_in_temp']:.1f} degC"
        )
        self.return_label.setText(f"Annulus return temperature: {status['return_temp']:.1f} degC")
        self.bit_label.setText(f"Bit crossover temperature: {status['bit_temp']:.1f} degC")
        self.area_label.setText(
            f"Pipe area: {self.engine.area_pipe * 1.0e4:.1f} cm^2 | "
            f"Cased annulus: {self.engine.cased_annulus_area * 1.0e4:.1f} cm^2 | "
            f"Open-hole annulus: {self.engine.open_hole_annulus_area * 1.0e4:.1f} cm^2"
        )
        self.velocity_label.setText(
            f"Pipe velocity: {status['v_pipe']:.2f} m/s | "
            f"Annulus velocity cased/open: {status['v_ann_cased']:.2f} / "
            f"{status['v_ann_open']:.2f} m/s"
        )
        self.transfer_label.setText(
            f"Cement top: {status['cement_top_depth']:.0f} m TVD | "
            f"Shoe: {status['casing_shoe_depth']:.0f} m TVD | TD: {status['td']:.0f} m TVD | "
            f"U(pipe-annulus) cased/open: {status['u_pipe_cased']:.1f} / "
            f"{status['u_pipe_open']:.1f} W/m^2-K | "
            f"U(annulus-formation) water/cement/open: "
            f"{fmt_optional(status['u_form_water_cased'], 1)} / "
            f"{fmt_optional(status['u_form_cemented_cased'], 1)} / "
            f"{fmt_optional(status['u_form_open'], 1)} W/m^2-K | "
            f"R_total water/cement/open: "
            f"{fmt_optional(status['r_form_water_cased'], 4)} / "
            f"{fmt_optional(status['r_form_cemented_cased'], 4)} / "
            f"{fmt_optional(status['r_form_open'], 4)} K m/W"
        )
        self.config_label.setText(
            f"Thermal config: steel {self.engine.steel_k:.1f}, cement {self.engine.cement_k:.2f}, "
            f"water gap {self.engine.water_gap_k:.2f}, rock {self.engine.rock_k:.2f} W/m-K | "
            f"cased/open rock depth: "
            f"{self.engine.rock_radial_depth_cased:.2f} / {self.engine.rock_radial_depth_open:.2f} m | "
            f"cement sheath: {status['cement_thickness_mm']:.1f} mm radial"
        )
        self.update_plot()

    def update_plot(self):
        self.line_geo.set_xdata(self.engine.T_geo)
        self.line_geo.set_ydata(self.engine.z)
        self.line_pipe.set_xdata(self.engine.T_pipe)
        self.line_pipe.set_ydata(self.engine.z)
        self.line_ann.set_xdata(self.engine.T_annulus)
        self.line_ann.set_ydata(self.engine.z)
        self.casing_shoe_line.set_ydata([self.engine.casing_shoe_depth, self.engine.casing_shoe_depth])
        self.casing_shoe_label.set_position((0.98, self.engine.casing_shoe_depth))
        self.cement_top_line.set_ydata([self.engine.cement_top_depth, self.engine.cement_top_depth])
        self.cement_top_label.set_position((0.98, self.engine.cement_top_depth))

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
        self.ax_profile.set_ylim(self.engine.depth_total, 0.0)
        self.casing_shoe_label.set_visible(True)
        self.cement_top_label.set_visible(True)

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


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
