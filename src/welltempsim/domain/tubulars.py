from __future__ import annotations

from dataclasses import dataclass
import math

from welltempsim.units import inches_to_m, m_to_inches


def tubular_id_from_od_and_weight(
    od_in: float,
    weight_lbft: float,
    steel_density_lbft3: float = 490.0,
) -> float:
    steel_area_ft2 = float(weight_lbft) / float(steel_density_lbft3)
    steel_area_in2 = steel_area_ft2 * 144.0
    id_sq_in2 = float(od_in) ** 2 - 4.0 * steel_area_in2 / math.pi
    if id_sq_in2 <= 0.0:
        raise ValueError("Computed tubular ID is non-physical for the selected OD and weight.")
    return inches_to_m(math.sqrt(id_sq_in2))


@dataclass(frozen=True)
class TubularSpec:
    name: str
    od_in: float
    weight_lbft: float
    hole_diameter_in: float | None = None

    @property
    def id_m(self) -> float:
        return tubular_id_from_od_and_weight(self.od_in, self.weight_lbft)

    @property
    def id_in(self) -> float:
        return m_to_inches(self.id_m)

    @property
    def od_m(self) -> float:
        return inches_to_m(self.od_in)

    @property
    def hole_diameter_m(self) -> float | None:
        if self.hole_diameter_in is None:
            return None
        return inches_to_m(self.hole_diameter_in)
