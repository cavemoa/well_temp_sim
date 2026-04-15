from __future__ import annotations

import numpy as np


INCH_TO_M = 0.0254
BBL_TO_M3 = 0.158987294928
US_GALLON_TO_M3 = 0.003785411784


def inches_to_m(value_in: float) -> float:
    return float(value_in) * INCH_TO_M


def m_to_inches(value_m: float) -> float:
    return float(value_m) / INCH_TO_M


def bbl_to_m3(value_bbl: float) -> float:
    return float(value_bbl) * BBL_TO_M3


def m3_to_bbl(value_m3: float) -> float:
    return float(value_m3) / BBL_TO_M3


def gpm_to_m3s(value_gpm: float) -> float:
    return float(value_gpm) * US_GALLON_TO_M3 / 60.0


def m3s_to_gpm(value_m3s: float) -> float:
    return float(value_m3s) * 60.0 / US_GALLON_TO_M3


def integrate_trapezoid(y_values, x_values) -> float:
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(y_values, x_values))
    return float(np.trapz(y_values, x_values))
