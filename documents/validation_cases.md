# WellTempSim Validation Cases

## Current Validation Level

The current validation is intended to confirm that the new modular app is stable and internally consistent.

It currently includes:

- Python compile checks for the new application modules
- automated tests for config loading, default construction assembly, engine stepping, and offscreen UI launch
- manual smoke runs of the full application

## Default Scenario

The default startup scenario is the first reference case for the new app:

- TD `5100 m TVD`
- production shoe `4200 m TVD`
- production cement top `3200 m TVD`
- `7 5/8 in, 29.7 lb/ft` production casing in `9.5 in` hole
- three upper casing strings from the geometry catalog
- `4 in, 12.9 lb/ft` drill pipe
- `6 3/4 in` bit
- `275 US gpm`
- `314.5 bbl` active tank volume
- `SBM` with `30%` water

This case is useful as a regression reference whenever the code changes.

## Recommended Next Calibration Cases

For future field calibration, collect and document cases with:

- measured surface return temperature
- pump on and pump off transitions
- standpipe or inlet temperature if available
- pit or active tank temperature
- well depth and casing program
- cement tops where known
- mud type and estimated water/oil ratio
- flow rate and circulation schedule

The most useful comparison targets are:

- annulus return temperature
- tank temperature
- bit or deep circulating temperature when available
- time response after pumps off

## Calibration Workflow

1. Recreate the actual well geometry in the YAML files.
2. Confirm the startup geothermal assumptions.
3. Match the mud system and water fraction.
4. Compare return temperature over time.
5. Tune only a small number of sensitive thermal parameters first:
   - `rock_k`
   - `rock_radial_depth_cased_m`
   - `rock_radial_depth_open_m`
   - `cement_k_w_per_mk`
   - `tank_ua_w_per_k`
6. Document the tuned parameter set used for each validation case.

## Important Caution

`WellTempSim` is now a more physically grounded simulator than the frozen reference script, but it is still an engineering scenario tool rather than a certified field model. Validation against measured wells should remain part of the workflow whenever the simulator is used to interpret real operations.
