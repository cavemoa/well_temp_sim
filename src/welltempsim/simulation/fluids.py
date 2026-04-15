from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class MudProperties:
    rho: float
    cp: float
    thermal_k: float
    viscosity: float


def mud_properties(mud_type: str, sbm_water_fraction: float, reference_temp: float) -> MudProperties:
    temp = float(reference_temp)
    if mud_type == "WBM":
        rho_ref = 1200.0
        cp_ref = 3800.0
        thermal_k = 0.58
        mu_ref = 0.035
        expansion = 3.0e-4
        cp_slope = 1.5
        rho = max(700.0, rho_ref * (1.0 - expansion * (temp - 20.0)))
        cp = max(1500.0, cp_ref + cp_slope * (temp - 20.0))
        viscosity = max(0.003, mu_ref * math.exp(-0.018 * (temp - 20.0)))
        return MudProperties(rho=rho, cp=cp, thermal_k=thermal_k, viscosity=viscosity)

    water_vol = min(0.95, max(0.0, sbm_water_fraction))
    oil_vol = 1.0 - water_vol

    rho_water = max(950.0, 998.0 * (1.0 - 2.8e-4 * (temp - 20.0)))
    cp_water = 4180.0
    k_water = 0.60
    mu_water = max(0.00025, 0.0010 * math.exp(-0.025 * (temp - 20.0)))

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
    return MudProperties(rho=rho, cp=cp, thermal_k=thermal_k, viscosity=viscosity)
