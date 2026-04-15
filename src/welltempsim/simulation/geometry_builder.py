from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from welltempsim.domain import ThermalModelConfig, WellConstruction
from welltempsim.simulation.radial_resistance import RadialPath, build_radial_paths
from welltempsim.units import integrate_trapezoid


@dataclass(frozen=True)
class GeometryProfile:
    z: np.ndarray
    dz: float
    area_pipe: float
    pipe_perimeter: float
    pipe_od_m: float
    pipe_id_m: float
    annulus_id: np.ndarray
    annulus_area: np.ndarray
    annulus_hydraulic_diameter: np.ndarray
    section_perimeter: np.ndarray
    radial_paths: tuple[RadialPath, ...]
    production_water_mask: np.ndarray
    production_cement_mask: np.ndarray
    open_hole_mask: np.ndarray
    cased_annulus_area: float
    open_hole_annulus_area: float
    pipe_volume_m3: float
    annulus_volume_m3: float
    wellbore_volume_m3: float


def build_geometry_profile(
    construction: WellConstruction,
    thermal_config: ThermalModelConfig,
    target_node_spacing_m: float,
) -> GeometryProfile:
    depth_total = construction.total_depth_m
    nodes = max(80, int(round(depth_total / target_node_spacing_m)) + 1)
    z = np.linspace(0.0, depth_total, nodes)
    dz = float(z[1] - z[0])

    drill_pipe = construction.drill_pipe
    production = construction.production_casing
    open_hole = construction.open_hole

    pipe_od_m = drill_pipe.od_m
    pipe_id_m = drill_pipe.id_m
    area_pipe = math.pi * pipe_id_m**2 / 4.0
    pipe_perimeter = math.pi * pipe_od_m

    production_water_mask = z < production.cement_top_m
    production_cement_mask = (z <= production.shoe_depth_m) & (z >= production.cement_top_m)
    open_hole_mask = z > production.shoe_depth_m

    annulus_id = np.where(z <= production.shoe_depth_m, production.id_m, open_hole.diameter_m)
    annulus_area = math.pi * (annulus_id**2 - pipe_od_m**2) / 4.0
    section_perimeter = math.pi * annulus_id
    annulus_hydraulic_diameter = annulus_id - pipe_od_m

    radial_paths = build_radial_paths(construction, z, thermal_config)

    cased_annulus_area = math.pi * (production.id_m**2 - pipe_od_m**2) / 4.0
    open_hole_annulus_area = math.pi * (open_hole.diameter_m**2 - pipe_od_m**2) / 4.0
    pipe_volume_m3 = area_pipe * depth_total
    annulus_volume_m3 = integrate_trapezoid(annulus_area, z)
    wellbore_volume_m3 = pipe_volume_m3 + annulus_volume_m3

    return GeometryProfile(
        z=z,
        dz=dz,
        area_pipe=area_pipe,
        pipe_perimeter=pipe_perimeter,
        pipe_od_m=pipe_od_m,
        pipe_id_m=pipe_id_m,
        annulus_id=annulus_id,
        annulus_area=annulus_area,
        annulus_hydraulic_diameter=annulus_hydraulic_diameter,
        section_perimeter=section_perimeter,
        radial_paths=radial_paths,
        production_water_mask=production_water_mask,
        production_cement_mask=production_cement_mask,
        open_hole_mask=open_hole_mask,
        cased_annulus_area=cased_annulus_area,
        open_hole_annulus_area=open_hole_annulus_area,
        pipe_volume_m3=pipe_volume_m3,
        annulus_volume_m3=annulus_volume_m3,
        wellbore_volume_m3=wellbore_volume_m3,
    )
