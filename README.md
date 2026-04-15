# WellTempSim

`WellTempSim` is a modular desktop simulator for exploring drilling-fluid temperature behavior in a constructed oil well during circulation and static soak.

It is the successor to the frozen reference build in [original_script/](./original_script/). The new application keeps the practical workflow of the original tool, but moves the code to a cleaner module-based structure and uses the full casing program in both the well schematic and the annulus-to-formation thermal model.

## Status

This repository now contains two applications:

- `original_script/`
  - the frozen single-file reference implementation
- `WellTempSim`
  - the new modular application under `src/welltempsim/`

Supporting project notes:

- [documents/welltempsim_transition_plan.md](./documents/welltempsim_transition_plan.md)
- [documents/architecture_notes.md](./documents/architecture_notes.md)
- [documents/validation_cases.md](./documents/validation_cases.md)

## Repository Layout

```text
well_temp_sim/
|- config/
|  |- thermal_model_config.yaml
|  `- well_geometry_catalog.yaml
|- documents/
|- notebooks/
|- original_script/
|- research/
|- src/
|  `- welltempsim/
|     |- app.py
|     |- config_loader.py
|     |- units.py
|     |- domain/
|     |- plotting/
|     |- simulation/
|     `- ui/
|- tests/
|- pyproject.toml
|- requirements.txt
|- requirements-dev.txt
`- run_welltempsim.py
```

## Main Features

- 1D two-stream thermal model with downward drill-pipe flow and upward annulus return flow
- circulating and static thermal evolution in a single scenario workflow
- mixed active surface-tank model with optional cooling duty
- water-based mud and synthetic-based mud options
- synthetic mud represented as a configurable water + Shell Saraline 185V style emulsion
- geometry catalogs using oilfield-style nominal `OD` and `lb/ft`
- full casing program and well-construction schematic
- multi-string radial heat-loss model outside the flowing annulus
- editable casing-program table for casing size, shoe depth, cement top, and annulus fill above cement
- tabbed Qt control panel with always-visible simulation controls
- production shoe and cement-top markers on the wellbore temperature profile
- temperature-history plot with selectable traces
- single stateful run/pause/resume button with color feedback
- preset simulation-rate selection: `10 mins/sec`, `30 mins/sec`, and `1 hr/sec`
- YAML-backed defaults for geometry and thermal parameters

## Installing

Install runtime dependencies with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

Install development and test dependencies with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
```

## Running The App

From the repository root:

```powershell
.\.venv\Scripts\python.exe .\run_welltempsim.py
```

You can also run the package entry point after installation:

```powershell
.\.venv\Scripts\python.exe -m welltempsim.app
```

The app opens in a ready state. Review the inputs, then click `Run Simulation` to start simulation time with circulation on by default.

Key controls:

- `Run Simulation` / `Pause Simulation` / `Resume Simulation`
  - one stateful button that starts, pauses, and resumes simulated time
  - orange while the simulation is actively running
- `Pumps Off` / `Pumps On`
  - stops or restarts circulation while the thermal state continues evolving
- `Reset State`
  - returns the model to the current inputs and clears the simulated history
- `Rate`
  - preset selector for `10 mins/sec`, `30 mins/sec`, or `1 hr/sec`

## UI Layout

The control panel is organized so the simulation actions stay visible while detailed inputs are separated into tabs.

Always visible:

- run/pause/resume button
- pumps on/off button
- reset button
- simulation-rate preset selector

Tabbed sections:

- `Formation And Depth`
- `Well Geometry`
- `Fluid And Cooling`
- `History Plot`
- `Current State`

The `Well Geometry` tab includes a `QTableView` casing-program editor. Each row represents a casing string and lets the user edit:

- casing size
- shoe depth
- cement top
- annulus fill above cement

The active casing program drives both the schematic and the thermal model.

## Default Scenario

Default startup values come from [config/thermal_model_config.yaml](./config/thermal_model_config.yaml) and [config/well_geometry_catalog.yaml](./config/well_geometry_catalog.yaml).

Current defaults:

- surface temperature: `15 degC`
- geothermal gradient: `2.7 degC / 100 m`
- total depth: `5100 m TVD`
- production shoe: `4200 m TVD`
- production cement top: `3200 m TVD`
- flow rate: `275 US gpm`
- active tank volume: `314.5 bbl`
- mud type: `SBM`
- SBM composition: `30% water / 70% synthetic base oil`

Default well construction shown in the schematic:

- `20 in, 94.0 lb/ft` surface casing in `26 in` hole, cement to surface
- `16 in, 84.0 lb/ft` intermediate 1 casing in `19 in` hole, cement to surface
- `10 3/4 in, 55.5 lb/ft` intermediate 2 casing in `13.5 in` hole, cement top `2800 m`
- `7 5/8 in, 29.7 lb/ft` production casing in `9.5 in` hole, cement top `3200 m`
- `6 3/4 in` open hole below the production shoe
- `4 in, 12.9 lb/ft` drill pipe

## Physics Model

### Overview

The simulator uses a transient 1D energy model with three coupled thermal subsystems:

- the drill-pipe fluid
- the annulus fluid
- the active surface tank

The formation temperature is imposed from a geothermal profile, while heat is exchanged:

- between pipe and annulus
- between annulus and the surrounding well construction and rock
- between the surface tank and ambient conditions

### 1. Geothermal Profile

Formation temperature is prescribed as:

```text
T_geo(z) = T_surface + G * z
```

where:

- `T_surface` is the mean near-surface formation temperature
- `G` is the geothermal gradient in `degC/m`
- `z` is depth in `m TVD`

### 2. Axial Energy Transport

The solver represents:

- downward advection in the drill pipe when pumps are on
- upward advection in the annulus when pumps are on
- axial thermal dispersion in both streams
- diffusive equalization when pumps are off

In simplified form:

```text
dT_pipe/dt = advection + axial dispersion + q_pipe<->annulus
dT_ann/dt  = advection + axial dispersion + q_annulus<->pipe + q_annulus<->formation
```

This is discretized on a depth grid and stepped explicitly using internal timesteps chosen from:

- the requested simulation rate
- an internally estimated stability limit based on advection, dispersion, and tank response

### 3. Surface Tank Model

The tank is modeled as a perfectly mixed active volume:

```text
dT_tank/dt = (return enthalpy + ambient exchange - cooling duty) / (m_tank * cp)
```

The model tracks:

- active surface volume in `bbl`
- total wellbore volume
- total active system volume
- wellbore circulation time
- tank turnover time

### 4. Mud Thermophysical Properties

#### Water-based mud

For `WBM`, the simulator uses engineering property trends for:

- density
- heat capacity
- thermal conductivity
- viscosity

as functions of reference temperature.

#### Synthetic-based mud

For `SBM`, the simulator models a water-in-synthetic emulsion with a configurable water fraction.

The base oil is represented as a Saraline 185V style low-viscosity synthetic paraffinic oil.

The effective emulsion heat capacity is calculated as a mass-weighted mixture:

```text
cp_mix = w_water * cp_water + w_oil * cp_oil
```

where the mass fractions are derived from the user-selected volume fractions and component densities.

### 5. Pipe-To-Annulus Heat Transfer

The model estimates internal convective coefficients using Reynolds and Prandtl number correlations and combines:

- inside-pipe convection
- drill-pipe steel conduction
- annulus-side convection

to produce an effective `U_pipe(z)` between the two flowing streams.

### 6. Annulus-To-Formation Heat Transfer

At each depth node, `WellTempSim` builds a radial thermal path outward from the flowing annulus wall through the full constructed well.

Depending on depth, that path may include:

- production casing steel
- cement or water above the production cement top
- intermediate casing steels
- water or cement in outer annuli
- surface or intermediate hole boundaries
- rock conduction to a far-field radius

For each depth node, total radial resistance is assembled as:

```text
R_total = R_conv,annulus + sum(R_layers) + R_rock
```

and then converted to an effective annulus-to-formation coefficient:

```text
U_form = 1 / (R_total * 2*pi*r_wall)
```

This means the thermal solver now uses the same multi-string construction concept shown in the well schematic, rather than only the production casing plus a hard-coded cased/open-hole switch.

## Key Assumed Parameters

Frequently adjusted parameters are exposed in the UI. Less frequently changed thermal parameters are stored in [config/thermal_model_config.yaml](./config/thermal_model_config.yaml).

Current default thermal assumptions:

- steel conductivity: `45.0 W/m-K`
- cement conductivity: `1.5 W/m-K`
- water-gap conductivity: `0.6 W/m-K`
- rock conductivity: `2.5 W/m-K`
- cased-hole rock radial depth: `1.0 m`
- open-hole rock radial depth: `10.0 m`
- open-hole roughness factor: `1.2`
- tank `UA`: `1800 W/K`

Important interpretation notes:

- these are engineering assumptions, not a field-certified thermal package
- `rock radial depth` acts as an effective far-field boundary assumption
- the base-oil properties for the Saraline-style SBM are representative, not vendor-calibrated
- tubular IDs are estimated from nominal `OD` and `lb/ft`, which is appropriate for scenario work but not a substitute for a full casing or drillpipe specification sheet

## Configuration Files

### `config/well_geometry_catalog.yaml`

This file defines:

- drill-pipe options
- casing options
- bit sizes
- the upper casing program shown in the schematic and used by the radial thermal model

In the UI, casing rows are selected from this catalog in the geometry table rather than typed manually.

### `config/thermal_model_config.yaml`

This file defines:

- thermal conductivities
- rock far-field assumptions
- tank ambient heat-loss coefficient
- startup defaults for surface temperature, geothermal gradient, TD, production shoe, production cement top, flow rate, and tank volume

## Python Module Structure

### `src/welltempsim/units.py`

Unit conversions and shared numerical helpers.

### `src/welltempsim/config_loader.py`

Loads YAML configuration into typed domain objects.

### `src/welltempsim/domain/`

Defines the geometry and configuration data models:

- `TubularSpec`
- `CasingString`
- `OpenHoleSection`
- `WellConstruction`
- `GeometryCatalog`
- `ThermalModelConfig`

### `src/welltempsim/simulation/fluids.py`

Mud property models for `WBM` and the configurable synthetic emulsion.

### `src/welltempsim/simulation/geometry_builder.py`

Builds the depthwise geometry profile used by the solver:

- depth grid
- annulus IDs
- annulus areas
- hydraulic diameters
- interval masks
- wellbore volumes

### `src/welltempsim/simulation/radial_resistance.py`

Builds the per-depth radial layer stack and computes:

- total radial resistance
- effective annulus-to-formation `U`

### `src/welltempsim/simulation/engine.py`

Holds the thermal state and steps the simulation through time.

### `src/welltempsim/plotting/well_schematic.py`

Draws the well construction schematic from the same `WellConstruction` object used by the engine.

### `src/welltempsim/ui/main_window.py`

Qt user interface, control wiring, geometry editing, live status text, and plot updates.

### `src/welltempsim/ui/casing_program_table.py`

Model and delegates for the editable casing-program `QTableView`.

### `src/welltempsim/app.py`

Application entry point that sets the Qt backend and launches the main window.

## Testing

Automated tests live in [tests/](./tests/).

Current coverage includes:

- config loading
- default well-construction assembly
- engine initialization and stepping
- offscreen UI smoke launch

Run the tests with:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest -q
```

## Development Notes

- the old script remains preserved in `original_script/`
- the new app is designed for continued extension
- the next likely modeling upgrades are:
  - cuttings thermal effects
  - more explicit hydraulic segmentation
  - calibration against historical well return-temperature data

## Limitations

- the solver is explicit rather than fully implicit
- the model is best suited to plausible scenario exploration, trend comparison, and engineering intuition
- the multi-string thermal path is more realistic than the old model, but it is still not a full commercial wellbore thermal simulator
- results should be calibrated against measured well data before being used for operational decisions
