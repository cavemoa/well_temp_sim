from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from welltempsim.domain import ThermalModelConfig, WellConstruction


@dataclass(frozen=True)
class ResistanceLayer:
    label: str
    inner_radius_m: float
    outer_radius_m: float
    conductivity_w_per_mk: float
    material: str


@dataclass(frozen=True)
class RadialPath:
    annulus_wall_radius_m: float
    layers: tuple[ResistanceLayer, ...]
    rock_start_radius_m: float
    rock_far_radius_m: float
    rock_conductivity_w_per_mk: float
    regime: str


def cylindrical_conduction_resistance(
    inner_radius_m: float,
    outer_radius_m: float,
    conductivity_w_per_mk: float,
) -> float:
    if outer_radius_m <= inner_radius_m or conductivity_w_per_mk <= 0.0:
        return 0.0
    return math.log(outer_radius_m / inner_radius_m) / (
        2.0 * math.pi * conductivity_w_per_mk
    )


def build_radial_path_for_depth(
    construction: WellConstruction,
    depth_m: float,
    thermal_config: ThermalModelConfig,
) -> RadialPath:
    present_strings = list(construction.strings_present_at_depth(depth_m))
    if not present_strings:
        wall_radius_m = construction.open_hole.diameter_m / 2.0
        rock_start = wall_radius_m
        rock_far = rock_start + thermal_config.rock_radial_depth_open
        return RadialPath(
            annulus_wall_radius_m=wall_radius_m,
            layers=tuple(),
            rock_start_radius_m=rock_start,
            rock_far_radius_m=rock_far,
            rock_conductivity_w_per_mk=thermal_config.rock_k,
            regime="open_hole",
        )

    layers: list[ResistanceLayer] = []
    current_index = len(present_strings) - 1
    current_string = present_strings[current_index]
    wall_radius_m = current_string.id_m / 2.0
    flow_fill = current_string.fill_material_at_depth(depth_m)
    regime = "production_cement" if flow_fill == "cement" else "production_water"

    while True:
        layers.append(
            ResistanceLayer(
                label=f"{current_string.name} steel",
                inner_radius_m=current_string.id_m / 2.0,
                outer_radius_m=current_string.od_m / 2.0,
                conductivity_w_per_mk=thermal_config.steel_k,
                material="steel",
            )
        )

        outer_string = present_strings[current_index - 1] if current_index > 0 else None
        if outer_string is None:
            outer_boundary_radius_m = current_string.hole_diameter_m / 2.0
        else:
            outer_boundary_radius_m = outer_string.id_m / 2.0

        fill_material = current_string.fill_material_at_depth(depth_m)
        fill_k = (
            thermal_config.cement_k
            if fill_material == "cement"
            else thermal_config.water_gap_k
        )
        layers.append(
            ResistanceLayer(
                label=f"{current_string.name} annulus {fill_material}",
                inner_radius_m=current_string.od_m / 2.0,
                outer_radius_m=outer_boundary_radius_m,
                conductivity_w_per_mk=fill_k,
                material=fill_material,
            )
        )

        if outer_string is None:
            rock_start = outer_boundary_radius_m
            rock_far = rock_start + thermal_config.rock_radial_depth_cased
            return RadialPath(
                annulus_wall_radius_m=wall_radius_m,
                layers=tuple(layers),
                rock_start_radius_m=rock_start,
                rock_far_radius_m=rock_far,
                rock_conductivity_w_per_mk=thermal_config.rock_k,
                regime=regime,
            )

        current_string = outer_string
        current_index -= 1


def build_radial_paths(
    construction: WellConstruction,
    depth_grid,
    thermal_config: ThermalModelConfig,
) -> tuple[RadialPath, ...]:
    return tuple(
        build_radial_path_for_depth(construction, float(depth_m), thermal_config)
        for depth_m in depth_grid
    )


def annulus_formation_heat_transfer(radial_paths: tuple[RadialPath, ...], h_ann) -> dict[str, np.ndarray]:
    h_ann_arr = np.asarray(h_ann, dtype=float)
    u_form = np.zeros(len(radial_paths), dtype=float)
    r_total = np.zeros(len(radial_paths), dtype=float)

    for index, path in enumerate(radial_paths):
        wall_radius = max(path.annulus_wall_radius_m, 1e-9)
        r_conv = 1.0 / (max(h_ann_arr[index], 1e-9) * 2.0 * math.pi * wall_radius)
        r_solid = 0.0
        for layer in path.layers:
            r_solid += cylindrical_conduction_resistance(
                layer.inner_radius_m,
                layer.outer_radius_m,
                layer.conductivity_w_per_mk,
            )
        r_rock = cylindrical_conduction_resistance(
            path.rock_start_radius_m,
            path.rock_far_radius_m,
            path.rock_conductivity_w_per_mk,
        )
        total = r_conv + r_solid + r_rock
        r_total[index] = total
        u_form[index] = 1.0 / (total * 2.0 * math.pi * wall_radius)

    return {"u_form": u_form, "r_total": r_total}
