from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from welltempsim.domain import ThermalModelConfig, WellConstruction
from welltempsim.simulation.fluids import mud_properties
from welltempsim.simulation.geometry_builder import GeometryProfile, build_geometry_profile
from welltempsim.simulation.radial_resistance import annulus_formation_heat_transfer
from welltempsim.units import bbl_to_m3, m3_to_bbl


class WellboreSimulationEngine:
    def __init__(self, thermal_config: ThermalModelConfig):
        self.thermal_config = thermal_config
        self.target_node_spacing = 30.0

        self.surface_temp = thermal_config.defaults.surface_temp_degc
        self.geo_gradient = thermal_config.defaults.geothermal_gradient_degc_per_m
        self.flow_rate = thermal_config.defaults.flow_rate_m3s
        self.tank_volume_bbl = thermal_config.defaults.active_tank_bbl
        self.tank_volume = bbl_to_m3(self.tank_volume_bbl)
        self.cooling_power = 0.0
        self.mud_type = "SBM"
        self.sbm_water_fraction = 0.30
        self.pumps_on = True
        self.elapsed_time = 0.0

        self.construction: WellConstruction | None = None
        self.geometry_profile: GeometryProfile | None = None

        self.z = np.array([])
        self.dz = 1.0
        self.T_geo = np.array([])
        self.T_pipe = np.array([])
        self.T_annulus = np.array([])
        self.T_tank = self.surface_temp
        self.last_transport: dict[str, np.ndarray | float] = {}

    @property
    def depth_total(self) -> float:
        if self.construction is None:
            return self.thermal_config.defaults.td_m_tvd
        return self.construction.total_depth_m

    def set_well_profile(self, surface_temp: float, geo_gradient: float) -> None:
        self.surface_temp = surface_temp
        self.geo_gradient = geo_gradient

    def set_construction(self, construction: WellConstruction) -> None:
        errors = construction.validate()
        if errors:
            raise ValueError(errors[0])
        self.construction = construction
        self.geometry_profile = build_geometry_profile(
            construction,
            self.thermal_config,
            self.target_node_spacing,
        )
        self.z = self.geometry_profile.z
        self.dz = self.geometry_profile.dz

    def set_operating_conditions(
        self,
        flow_rate: float | None = None,
        cooling_power: float | None = None,
        tank_volume_bbl: float | None = None,
        mud_type: str | None = None,
        sbm_water_fraction: float | None = None,
    ) -> None:
        if flow_rate is not None:
            self.flow_rate = max(0.0, float(flow_rate))
        if cooling_power is not None:
            self.cooling_power = max(0.0, float(cooling_power))
        if tank_volume_bbl is not None:
            self.tank_volume_bbl = max(1.0, float(tank_volume_bbl))
            self.tank_volume = bbl_to_m3(self.tank_volume_bbl)
        if mud_type is not None:
            self.mud_type = mud_type
        if sbm_water_fraction is not None:
            self.sbm_water_fraction = min(0.95, max(0.0, float(sbm_water_fraction)))

    def reset_state(self) -> None:
        if self.geometry_profile is None:
            return
        self.T_geo = self.surface_temp + self.geo_gradient * self.z
        self.T_pipe = np.copy(self.T_geo)
        self.T_annulus = np.copy(self.T_geo)
        self.T_tank = self.surface_temp
        self.elapsed_time = 0.0
        self.last_transport = self.get_transport_terms()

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

    def _ensure_ready(self) -> None:
        if self.geometry_profile is None:
            raise RuntimeError("Construction must be configured before simulation.")

    def get_transport_terms(self) -> dict[str, np.ndarray | float]:
        self._ensure_ready()
        profile = self.geometry_profile
        assert profile is not None

        mean_temp = (
            float(np.mean(self.T_pipe))
            + float(np.mean(self.T_annulus))
            + float(self.T_tank)
        ) / 3.0
        mud = mud_properties(self.mud_type, self.sbm_water_fraction, mean_temp)

        alpha = mud.thermal_k / max(mud.rho * mud.cp, 1e-9)
        v_pipe = self.flow_rate / profile.area_pipe if self.pumps_on and self.flow_rate > 0.0 else 0.0
        if self.pumps_on and self.flow_rate > 0.0:
            v_ann = self.flow_rate / profile.annulus_area
        else:
            v_ann = np.zeros_like(profile.annulus_area)

        prandtl = max(0.7, mud.cp * mud.viscosity / max(mud.thermal_k, 1e-9))
        re_pipe = mud.rho * v_pipe * profile.pipe_id_m / max(mud.viscosity, 1e-9)
        re_ann = mud.rho * v_ann * profile.annulus_hydraulic_diameter / max(mud.viscosity, 1e-9)

        nu_pipe = self.nusselt_number(re_pipe, prandtl)
        nu_ann = self.nusselt_number(re_ann, prandtl)

        h_pipe = max(20.0, nu_pipe * mud.thermal_k / max(profile.pipe_id_m, 1e-9))
        roughness_factor = np.where(
            profile.open_hole_mask,
            self.thermal_config.open_hole_roughness_factor if self.pumps_on and self.flow_rate > 0.0 else 1.0,
            1.0,
        )
        h_ann = np.maximum(
            10.0,
            roughness_factor * nu_ann * mud.thermal_k / np.maximum(profile.annulus_hydraulic_diameter, 1e-9),
        )

        wall_resistance = (
            profile.pipe_od_m * math.log(profile.pipe_od_m / profile.pipe_id_m) / (2.0 * self.thermal_config.steel_k)
        )
        u_pipe = 1.0 / (
            profile.pipe_od_m / (h_pipe * profile.pipe_id_m) + wall_resistance + 1.0 / h_ann
        )

        radial_result = annulus_formation_heat_transfer(profile.radial_paths, h_ann)

        if self.pumps_on and self.flow_rate > 0.0:
            dispersion_pipe = alpha + 0.05 * v_pipe * profile.pipe_id_m
            dispersion_ann = alpha + 0.05 * v_ann * profile.annulus_hydraulic_diameter
        else:
            dispersion_pipe = alpha * 2.0
            dispersion_ann = np.full_like(profile.annulus_area, alpha * 2.0)

        return {
            "rho": mud.rho,
            "cp": mud.cp,
            "k": mud.thermal_k,
            "mu": mud.viscosity,
            "alpha": alpha,
            "v_pipe": v_pipe,
            "v_ann": v_ann,
            "u_pipe": u_pipe,
            "u_form": radial_result["u_form"],
            "r_total_form": radial_result["r_total"],
            "h_ann": h_ann,
            "dispersion_pipe": dispersion_pipe,
            "dispersion_ann": dispersion_ann,
        }

    def estimate_stable_timestep(self, transport=None) -> float:
        self._ensure_ready()
        if transport is None:
            transport = self.get_transport_terms()
        profile = self.geometry_profile
        assert profile is not None

        max_velocity = max(
            abs(float(transport["v_pipe"])),
            float(np.max(np.abs(np.asarray(transport["v_ann"])))),
        )
        max_dispersion = max(
            float(transport["dispersion_pipe"]),
            float(np.max(np.asarray(transport["dispersion_ann"]))),
            1e-12,
        )

        if max_velocity > 1e-9:
            dt_adv = 0.45 * profile.dz / max_velocity
        else:
            dt_adv = 1.0e9

        dt_diff = 0.20 * profile.dz**2 / max_dispersion
        tank_mass = self.tank_volume * float(transport["rho"])
        mass_flow = float(transport["rho"]) * self.flow_rate if self.pumps_on else 0.0
        tank_response = mass_flow * float(transport["cp"]) + self.thermal_config.tank_ua
        if tank_response > 1e-9:
            dt_tank = 0.20 * tank_mass * float(transport["cp"]) / tank_response
        else:
            dt_tank = 1.0e9

        return max(0.1, min(dt_adv, dt_diff, dt_tank, 300.0))

    def laplacian(self, array, index: int) -> float:
        profile = self.geometry_profile
        assert profile is not None
        if index == 0:
            return float((array[1] - array[0]) / profile.dz**2)
        if index == len(array) - 1:
            return float((array[-2] - array[-1]) / profile.dz**2)
        return float((array[index + 1] - 2.0 * array[index] + array[index - 1]) / profile.dz**2)

    def step(self, dt: float) -> None:
        if dt <= 0.0:
            return
        self._ensure_ready()
        profile = self.geometry_profile
        assert profile is not None

        transport = self.get_transport_terms()
        self.last_transport = transport

        rho = float(transport["rho"])
        cp = float(transport["cp"])
        v_pipe = float(transport["v_pipe"])
        v_ann = np.asarray(transport["v_ann"])
        u_pipe = np.asarray(transport["u_pipe"])
        u_form = np.asarray(transport["u_form"])
        dispersion_pipe = float(transport["dispersion_pipe"])
        dispersion_ann = np.asarray(transport["dispersion_ann"])

        pipe_new = np.copy(self.T_pipe)
        ann_new = np.copy(self.T_annulus)
        mass_flow = rho * self.flow_rate if self.pumps_on else 0.0

        for i in range(len(profile.z)):
            annulus_area_i = profile.annulus_area[i]
            annulus_perimeter_i = profile.section_perimeter[i]
            v_ann_i = v_ann[i]
            u_pipe_i = u_pipe[i]
            u_form_i = u_form[i]
            dispersion_ann_i = dispersion_ann[i]

            q_pipe_to_ann = (
                u_pipe_i
                * profile.pipe_perimeter
                * (self.T_annulus[i] - self.T_pipe[i])
                / (rho * cp * profile.area_pipe)
            )
            q_ann_from_pipe = (
                u_pipe_i
                * profile.pipe_perimeter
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
                    adv_pipe = v_pipe * (self.T_pipe[i - 1] - self.T_pipe[i]) / profile.dz
                    diff_pipe = dispersion_pipe * self.laplacian(self.T_pipe, i)
                    pipe_new[i] = self.T_pipe[i] + dt * (adv_pipe + diff_pipe + q_pipe_to_ann)

                if i == len(profile.z) - 1:
                    ann_new[i] = pipe_new[i]
                else:
                    adv_ann = v_ann_i * (self.T_annulus[i + 1] - self.T_annulus[i]) / profile.dz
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

        ambient_exchange = self.thermal_config.tank_ua * (self.surface_temp - self.T_tank)
        tank_delta = dt * (
            heat_from_return + ambient_exchange - self.cooling_power
        ) / max(tank_mass * cp, 1e-9)
        self.T_tank = float(np.clip(self.T_tank + tank_delta, -10.0, 200.0))
        self.elapsed_time += dt

    @staticmethod
    def representative_section_value(values, mask) -> float | None:
        values_arr = np.asarray(values, dtype=float)
        mask_arr = np.asarray(mask, dtype=bool)
        if not np.any(mask_arr):
            return None
        return float(np.mean(values_arr[mask_arr]))

    def get_status(self) -> dict[str, float | None]:
        self._ensure_ready()
        profile = self.geometry_profile
        assert profile is not None
        self.last_transport = self.get_transport_terms()

        if self.flow_rate > 1e-12 and self.pumps_on:
            wellbore_circulation_time_hr = profile.wellbore_volume_m3 / self.flow_rate / 3600.0
            tank_turnover_time_hr = self.tank_volume / self.flow_rate / 3600.0
        else:
            wellbore_circulation_time_hr = None
            tank_turnover_time_hr = None

        cased_mask = ~profile.open_hole_mask
        return {
            "tank_temp": self.T_tank,
            "surface_in_temp": float(self.T_pipe[0]),
            "return_temp": float(self.T_annulus[0]),
            "bit_temp": float(self.T_pipe[-1]),
            "rho": float(self.last_transport["rho"]),
            "cp": float(self.last_transport["cp"]),
            "tank_volume_bbl": self.tank_volume_bbl,
            "wellbore_volume_bbl": m3_to_bbl(profile.wellbore_volume_m3),
            "system_volume_bbl": m3_to_bbl(profile.wellbore_volume_m3 + self.tank_volume),
            "wellbore_circulation_time_hr": wellbore_circulation_time_hr,
            "tank_turnover_time_hr": tank_turnover_time_hr,
            "v_pipe": float(self.last_transport["v_pipe"]),
            "v_ann_cased": self.representative_section_value(self.last_transport["v_ann"], cased_mask),
            "v_ann_open": self.representative_section_value(self.last_transport["v_ann"], profile.open_hole_mask),
            "u_pipe_cased": self.representative_section_value(self.last_transport["u_pipe"], cased_mask),
            "u_pipe_open": self.representative_section_value(self.last_transport["u_pipe"], profile.open_hole_mask),
            "u_form_water_cased": self.representative_section_value(
                self.last_transport["u_form"], profile.production_water_mask & cased_mask
            ),
            "u_form_cemented_cased": self.representative_section_value(
                self.last_transport["u_form"], profile.production_cement_mask & cased_mask
            ),
            "u_form_open": self.representative_section_value(
                self.last_transport["u_form"], profile.open_hole_mask
            ),
            "r_form_water_cased": self.representative_section_value(
                self.last_transport["r_total_form"], profile.production_water_mask & cased_mask
            ),
            "r_form_cemented_cased": self.representative_section_value(
                self.last_transport["r_total_form"], profile.production_cement_mask & cased_mask
            ),
            "r_form_open": self.representative_section_value(
                self.last_transport["r_total_form"], profile.open_hole_mask
            ),
            "casing_shoe_depth": self.construction.production_casing.shoe_depth_m if self.construction else None,
            "cement_top_depth": self.construction.production_casing.cement_top_m if self.construction else None,
            "td": self.depth_total,
            "cement_thickness_mm": (
                (self.construction.production_casing.hole_diameter_m - self.construction.production_casing.od_m)
                / 2.0
                * 1000.0
                if self.construction
                else None
            ),
            "cased_annulus_area_cm2": profile.cased_annulus_area * 1.0e4,
            "open_hole_annulus_area_cm2": profile.open_hole_annulus_area * 1.0e4,
            "pipe_area_cm2": profile.area_pipe * 1.0e4,
        }
