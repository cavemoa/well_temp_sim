# WellTempSim Architecture Notes

## Intent

`WellTempSim` separates the main concerns that had grown together inside the original single-file simulator:

- configuration loading
- geometry and construction data
- thermal state and solver logic
- plotting
- Qt UI

The important architectural rule is that the well construction should be a single source of truth. The same `WellConstruction` object now drives:

- the UI construction summary
- the well schematic
- the depthwise geometry profile
- the multi-string radial resistance calculation

## Main Data Flow

1. YAML is loaded by `config_loader.py`
2. Typed geometry/config objects are created in `domain/`
3. The UI builds an active `WellConstruction`
4. `simulation/geometry_builder.py` derives depthwise flow geometry
5. `simulation/radial_resistance.py` builds the external thermal path by depth
6. `simulation/engine.py` advances the pipe, annulus, and tank temperatures
7. `ui/main_window.py` updates the profile, history, and construction plots

## Why The Geometry Builder Matters

The old simulator relied on a few scalar values plus simple depth masks. That was workable for:

- one production casing
- one cement top
- one open-hole interval

It becomes fragile when multiple casing strings are added. The new geometry builder centralizes the derived depthwise arrays so the thermal engine does not need to keep growing more special-case logic.

## Why The Radial Resistance Module Matters

The major physics change in the new app is that `U_form(z)` is no longer based only on:

- cased section
- cemented section
- open-hole section

Instead, each depth node can include multiple concentric strings and fills. That makes the heat-loss model extensible for later work such as:

- alternate outer-annulus fill fluids
- more complex cement returns
- staged casing programs
- section-specific calibration
