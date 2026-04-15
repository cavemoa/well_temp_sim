from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import yaml

from welltempsim.domain import (
    BitSize,
    CasingString,
    GeometryCatalog,
    ThermalModelConfig,
    TubularSpec,
    WellDefaults,
)
from welltempsim.units import gpm_to_m3s, m3_to_bbl


def default_geometry_catalog_dict() -> dict:
    return {
        "defaults": {
            "drill_pipe": "4 in, 12.9 lb/ft",
            "casing": "7 5/8 in, 29.7 lb/ft",
            "bit": "6 3/4 in",
        },
        "drill_pipe": [
            {"name": "4 in, 12.9 lb/ft", "od_in": 4.0, "weight_lbft": 12.9},
            {"name": "4 in, 14.0 lb/ft", "od_in": 4.0, "weight_lbft": 14.0},
            {"name": "5 in, 19.5 lb/ft", "od_in": 5.0, "weight_lbft": 19.5},
        ],
        "casings": [
            {"name": "20 in, 94.0 lb/ft", "od_in": 20.0, "weight_lbft": 94.0, "hole_diameter_in": 26.0},
            {"name": "16 in, 84.0 lb/ft", "od_in": 16.0, "weight_lbft": 84.0, "hole_diameter_in": 19.0},
            {"name": "10 3/4 in, 55.5 lb/ft", "od_in": 10.75, "weight_lbft": 55.5, "hole_diameter_in": 13.5},
            {"name": "7 5/8 in, 26.4 lb/ft", "od_in": 7.625, "weight_lbft": 26.4, "hole_diameter_in": 9.5},
            {"name": "7 5/8 in, 29.7 lb/ft", "od_in": 7.625, "weight_lbft": 29.7, "hole_diameter_in": 9.5},
            {"name": "7 5/8 in, 33.7 lb/ft", "od_in": 7.625, "weight_lbft": 33.7, "hole_diameter_in": 9.5},
        ],
        "bit_sizes": [
            {"name": "6 3/4 in", "diameter_in": 6.75},
            {"name": "6 1/4 in", "diameter_in": 6.25},
            {"name": "6 1/8 in", "diameter_in": 6.125},
        ],
        "well_construction": [
            {
                "name": "Surface casing",
                "casing_name": "20 in, 94.0 lb/ft",
                "hole_diameter_in": 26.0,
                "shoe_depth_m": 300.0,
                "cement_top_m": 0.0,
            },
            {
                "name": "Intermediate 1",
                "casing_name": "16 in, 84.0 lb/ft",
                "hole_diameter_in": 19.0,
                "shoe_depth_m": 1000.0,
                "cement_top_m": 0.0,
            },
            {
                "name": "Intermediate 2",
                "casing_name": "10 3/4 in, 55.5 lb/ft",
                "hole_diameter_in": 13.5,
                "shoe_depth_m": 3190.0,
                "cement_top_m": 2800.0,
            },
        ],
    }


def default_thermal_model_config_dict() -> dict:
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
            "active_tank_bbl": round(m3_to_bbl(50.0), 1),
        },
    }


def _load_yaml_or_default(path: Path, default_data: dict) -> dict:
    if path.exists():
        with path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle) or {}
    return default_data


def load_geometry_catalog(config_dir: str | Path) -> GeometryCatalog:
    config_path = Path(config_dir) / "well_geometry_catalog.yaml"
    raw = _load_yaml_or_default(config_path, default_geometry_catalog_dict())
    defaults = raw.get("defaults", {})

    drill_pipe_options = tuple(
        TubularSpec(
            name=str(entry["name"]),
            od_in=float(entry["od_in"]),
            weight_lbft=float(entry["weight_lbft"]),
            hole_diameter_in=float(entry["hole_diameter_in"]) if "hole_diameter_in" in entry else None,
        )
        for entry in raw.get("drill_pipe", [])
    )
    casing_options = tuple(
        TubularSpec(
            name=str(entry["name"]),
            od_in=float(entry["od_in"]),
            weight_lbft=float(entry["weight_lbft"]),
            hole_diameter_in=float(entry.get("hole_diameter_in", entry["od_in"] + 1.0)),
        )
        for entry in raw.get("casings", [])
    )
    bit_sizes = tuple(
        BitSize(name=str(entry["name"]), diameter_in=float(entry["diameter_in"]))
        for entry in raw.get("bit_sizes", [])
    )

    if not drill_pipe_options or not casing_options or not bit_sizes:
        fallback = default_geometry_catalog_dict()
        return load_geometry_catalog_dict(fallback)

    casing_lookup = {entry.name: entry for entry in casing_options}
    upper_casing_program = []
    for entry in raw.get("well_construction", []):
        casing_name = str(entry.get("casing_name", ""))
        tubular = casing_lookup.get(casing_name)
        if tubular is None:
            continue
        upper_casing_program.append(
            CasingString(
                name=str(entry["name"]),
                tubular=TubularSpec(
                    name=tubular.name,
                    od_in=tubular.od_in,
                    weight_lbft=tubular.weight_lbft,
                    hole_diameter_in=float(entry.get("hole_diameter_in", tubular.hole_diameter_in or tubular.od_in)),
                ),
                shoe_depth_m=float(entry["shoe_depth_m"]),
                cement_top_m=float(entry.get("cement_top_m", 0.0)),
                top_depth_m=float(entry.get("top_depth_m", 0.0)),
                fill_above_cement=str(entry.get("fill_above_cement", "water")),
                role=str(entry.get("role", "casing")),
            )
        )

    return GeometryCatalog(
        drill_pipe_options=drill_pipe_options,
        casing_options=casing_options,
        bit_sizes=bit_sizes,
        upper_casing_program=tuple(sorted(upper_casing_program, key=lambda item: item.shoe_depth_m)),
        default_drill_pipe_name=str(defaults.get("drill_pipe", drill_pipe_options[0].name)),
        default_casing_name=str(defaults.get("casing", casing_options[0].name)),
        default_bit_name=str(defaults.get("bit", bit_sizes[0].name)),
    )


def load_geometry_catalog_dict(raw: dict) -> GeometryCatalog:
    temp_dir = Path(".")
    path = temp_dir / "__temp_geometry_catalog.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    try:
        return load_geometry_catalog(temp_dir)
    finally:
        path.unlink(missing_ok=True)


def load_thermal_model_config(config_dir: str | Path) -> ThermalModelConfig:
    config_path = Path(config_dir) / "thermal_model_config.yaml"
    raw = _load_yaml_or_default(config_path, default_thermal_model_config_dict())
    heat_transfer = raw.get("heat_transfer", {})
    surface_system = raw.get("surface_system", {})
    well_defaults = raw.get("well_defaults", {})
    defaults = default_thermal_model_config_dict()

    def numeric_value(source: dict, key: str, fallback: float, minimum: float | None = None) -> float:
        try:
            value = float(source.get(key, fallback))
        except (TypeError, ValueError):
            value = float(fallback)
        if minimum is not None:
            value = max(minimum, value)
        return value

    model_defaults = WellDefaults(
        surface_temp_degc=numeric_value(
            well_defaults,
            "surface_temp_degc",
            defaults["well_defaults"]["surface_temp_degc"],
        ),
        geothermal_gradient_degc_per_m=numeric_value(
            well_defaults,
            "geothermal_gradient_degc_per_100m",
            defaults["well_defaults"]["geothermal_gradient_degc_per_100m"],
            0.0,
        )
        / 100.0,
        td_m_tvd=numeric_value(
            well_defaults,
            "td_m_tvd",
            defaults["well_defaults"]["td_m_tvd"],
            100.0,
        ),
        casing_shoe_m_tvd=numeric_value(
            well_defaults,
            "casing_shoe_m_tvd",
            defaults["well_defaults"]["casing_shoe_m_tvd"],
            0.0,
        ),
        cement_top_m_tvd=numeric_value(
            well_defaults,
            "cement_top_m_tvd",
            defaults["well_defaults"]["cement_top_m_tvd"],
            0.0,
        ),
        flow_rate_m3s=gpm_to_m3s(
            numeric_value(
                well_defaults,
                "flow_rate_us_gpm",
                defaults["well_defaults"]["flow_rate_us_gpm"],
                0.0,
            )
        ),
        active_tank_bbl=numeric_value(
            well_defaults,
            "active_tank_bbl",
            defaults["well_defaults"]["active_tank_bbl"],
            1.0,
        ),
    )

    return ThermalModelConfig(
        steel_k=numeric_value(
            heat_transfer,
            "steel_k_w_per_mk",
            defaults["heat_transfer"]["steel_k_w_per_mk"],
            0.1,
        ),
        cement_k=numeric_value(
            heat_transfer,
            "cement_k_w_per_mk",
            defaults["heat_transfer"]["cement_k_w_per_mk"],
            0.05,
        ),
        water_gap_k=numeric_value(
            heat_transfer,
            "water_gap_k_w_per_mk",
            defaults["heat_transfer"]["water_gap_k_w_per_mk"],
            0.05,
        ),
        rock_k=numeric_value(
            heat_transfer,
            "rock_k_w_per_mk",
            defaults["heat_transfer"]["rock_k_w_per_mk"],
            0.05,
        ),
        rock_radial_depth_cased=numeric_value(
            heat_transfer,
            "rock_radial_depth_cased_m",
            defaults["heat_transfer"]["rock_radial_depth_cased_m"],
            0.05,
        ),
        rock_radial_depth_open=numeric_value(
            heat_transfer,
            "rock_radial_depth_open_m",
            defaults["heat_transfer"]["rock_radial_depth_open_m"],
            0.05,
        ),
        open_hole_roughness_factor=numeric_value(
            heat_transfer,
            "open_hole_roughness_factor",
            defaults["heat_transfer"]["open_hole_roughness_factor"],
            0.5,
        ),
        tank_ua=numeric_value(
            surface_system,
            "tank_ua_w_per_k",
            defaults["surface_system"]["tank_ua_w_per_k"],
            0.0,
        ),
        defaults=model_defaults,
    )
