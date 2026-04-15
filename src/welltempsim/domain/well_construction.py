from __future__ import annotations

from dataclasses import dataclass

from welltempsim.domain.tubulars import TubularSpec
from welltempsim.units import inches_to_m


@dataclass(frozen=True)
class BitSize:
    name: str
    diameter_in: float

    @property
    def diameter_m(self) -> float:
        return inches_to_m(self.diameter_in)


@dataclass(frozen=True)
class WellDefaults:
    surface_temp_degc: float
    geothermal_gradient_degc_per_m: float
    td_m_tvd: float
    casing_shoe_m_tvd: float
    cement_top_m_tvd: float
    flow_rate_m3s: float
    active_tank_bbl: float


@dataclass(frozen=True)
class ThermalModelConfig:
    steel_k: float
    cement_k: float
    water_gap_k: float
    rock_k: float
    rock_radial_depth_cased: float
    rock_radial_depth_open: float
    open_hole_roughness_factor: float
    tank_ua: float
    defaults: WellDefaults


@dataclass(frozen=True)
class CasingString:
    name: str
    tubular: TubularSpec
    shoe_depth_m: float
    cement_top_m: float
    top_depth_m: float = 0.0
    fill_above_cement: str = "water"
    role: str = "casing"

    @property
    def od_in(self) -> float:
        return self.tubular.od_in

    @property
    def od_m(self) -> float:
        return self.tubular.od_m

    @property
    def id_in(self) -> float:
        return self.tubular.id_in

    @property
    def id_m(self) -> float:
        return self.tubular.id_m

    @property
    def hole_diameter_in(self) -> float:
        if self.tubular.hole_diameter_in is None:
            raise ValueError(f"Hole diameter is not defined for {self.name}.")
        return self.tubular.hole_diameter_in

    @property
    def hole_diameter_m(self) -> float:
        return inches_to_m(self.hole_diameter_in)

    @property
    def weight_lbft(self) -> float:
        return self.tubular.weight_lbft

    def contains_depth(self, depth_m: float) -> bool:
        return self.top_depth_m <= depth_m <= self.shoe_depth_m

    def fill_material_at_depth(self, depth_m: float) -> str:
        return "cement" if depth_m >= self.cement_top_m else self.fill_above_cement


@dataclass(frozen=True)
class OpenHoleSection:
    name: str
    diameter_in: float
    top_depth_m: float
    bottom_depth_m: float

    @property
    def diameter_m(self) -> float:
        return inches_to_m(self.diameter_in)


@dataclass(frozen=True)
class GeometryCatalog:
    drill_pipe_options: tuple[TubularSpec, ...]
    casing_options: tuple[TubularSpec, ...]
    bit_sizes: tuple[BitSize, ...]
    upper_casing_program: tuple[CasingString, ...]
    default_drill_pipe_name: str
    default_casing_name: str
    default_bit_name: str

    def drill_pipe_by_name(self, name: str) -> TubularSpec:
        for entry in self.drill_pipe_options:
            if entry.name == name:
                return entry
        return self.drill_pipe_options[0]

    def casing_by_name(self, name: str) -> TubularSpec:
        for entry in self.casing_options:
            if entry.name == name:
                return entry
        return self.casing_options[0]

    def bit_by_name(self, name: str) -> BitSize:
        for entry in self.bit_sizes:
            if entry.name == name:
                return entry
        return self.bit_sizes[0]


@dataclass(frozen=True)
class WellConstruction:
    casing_strings: tuple[CasingString, ...]
    open_hole: OpenHoleSection
    drill_pipe: TubularSpec

    @property
    def total_depth_m(self) -> float:
        return self.open_hole.bottom_depth_m

    @property
    def production_casing(self) -> CasingString:
        return self.casing_strings[-1]

    def sorted_strings(self) -> tuple[CasingString, ...]:
        return tuple(sorted(self.casing_strings, key=lambda item: item.shoe_depth_m))

    def strings_present_at_depth(self, depth_m: float) -> tuple[CasingString, ...]:
        return tuple(item for item in self.sorted_strings() if item.contains_depth(depth_m))

    def validate(self) -> list[str]:
        errors: list[str] = []
        strings = list(self.sorted_strings())
        if not strings:
            errors.append("At least one casing string is required.")
            return errors

        if self.open_hole.bottom_depth_m <= self.open_hole.top_depth_m:
            errors.append("Open-hole bottom depth must be deeper than its top depth.")

        previous_shoe = -1.0
        previous_id_in: float | None = None
        for item in strings:
            if item.shoe_depth_m <= previous_shoe:
                errors.append("Casing shoes must increase with depth from outermost to innermost.")
            previous_shoe = item.shoe_depth_m

            if item.cement_top_m < item.top_depth_m:
                errors.append(f"Cement top for {item.name} cannot be above its top depth.")
            if item.cement_top_m > item.shoe_depth_m:
                errors.append(f"Cement top for {item.name} cannot be deeper than its shoe.")
            if item.id_in >= item.od_in:
                errors.append(f"{item.name} has non-physical casing ID >= OD.")
            if item.hole_diameter_in <= item.od_in:
                errors.append(f"{item.name} hole diameter must exceed casing OD.")
            if previous_id_in is not None and item.od_in >= previous_id_in:
                errors.append(f"{item.name} OD must fit inside the previous casing ID.")
            previous_id_in = item.id_in

        production = self.production_casing
        if abs(self.open_hole.top_depth_m - production.shoe_depth_m) > 1e-6:
            errors.append("Open-hole top depth must match the production-casing shoe depth.")
        if self.open_hole.diameter_in <= self.drill_pipe.od_in:
            errors.append("Open-hole diameter must exceed drill pipe OD.")
        if production.id_in <= self.drill_pipe.od_in:
            errors.append("Production casing ID must exceed drill pipe OD.")
        return errors

    def summary_rows(self) -> list[dict[str, float | str | bool]]:
        rows: list[dict[str, float | str | bool]] = []
        for item in self.sorted_strings():
            rows.append(
                {
                    "name": item.name,
                    "od_in": item.od_in,
                    "weight_lbft": item.weight_lbft,
                    "id_in": item.id_in,
                    "hole_diameter_in": item.hole_diameter_in,
                    "shoe_depth_m": item.shoe_depth_m,
                    "cement_top_m": item.cement_top_m,
                    "fill_above_cement": item.fill_above_cement,
                    "top_depth_m": item.top_depth_m,
                    "role": item.role,
                    "is_production": item is self.production_casing,
                }
            )
        return rows
