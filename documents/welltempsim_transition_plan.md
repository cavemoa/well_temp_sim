# WellTempSim Transition Plan

## Purpose

This document defines the transition from the current single-file reference application,
[original_script/well_temp_sim.py](../original_script/well_temp_sim.py), to a new module-based simulation app called
`WellTempSim`.

The goal is not to keep extending the current file indefinitely. Instead:

- `well_temp_sim.py` becomes the frozen reference implementation
- `WellTempSim` becomes the successor application
- the successor app is built around a clearer repository structure, explicit geometry models,
  and safer simulation interfaces

## Current Baseline

The current reference app already provides a strong baseline:

- 1D drill-pipe and annulus thermal model
- static and circulating modes
- tank temperature and surface cooling
- synthetic mud and water-based mud options
- production-casing geometry and open-hole geometry
- cased/open-hole and cement-top thermal resistance treatment
- well-construction schematic and YAML-backed geometry catalogs

It is also now large enough that further direct extension is risky:

- the script is about `1900+` lines
- physics, config loading, geometry, plotting, and Qt UI all live in one file
- the current thermal engine still assumes one active production string plus one open-hole
  interval, even though the UI now shows a more complete casing program

## Transition Decision

The transition should follow this rule:

- Do not continue major feature work directly in `well_temp_sim.py`
- Treat it as a reference build and regression oracle
- Build the next-generation app as `WellTempSim`

This keeps a working baseline available while allowing the new app to evolve with a cleaner
architecture.

## Target Outcomes

`WellTempSim` should support:

- a formal well-construction model with multiple casing strings
- geometry-driven thermal behavior based on the full construction
- shared config and geometry sources for both the solver and the schematic
- modular code that is easy to test and extend
- a repository layout that works well with GitHub and long-term version control

## Design Principles

The implementation should follow these principles:

1. Preserve a stable reference.
   `well_temp_sim.py` remains runnable and unchanged except for critical maintenance.

2. Separate concerns early.
   Geometry, configuration, simulation physics, plotting, and UI should not share one file.

3. Use one source of truth for geometry.
   The same well-construction data should drive:
   - the thermal solver
   - the construction schematic
   - UI summaries
   - validation rules

4. Prefer data models over depth-specific conditionals.
   The new app should not accumulate more hard-coded depth masks like "above shoe / below shoe"
   for every new string.

5. Change behavior in controlled stages.
   First modularize without changing results too much, then add more realistic geometry to the
   thermal model.

## Recommended Repository Structure

Recommended project layout for `WellTempSim`:

```text
WellTempSim/
├─ .gitignore
├─ README.md
├─ pyproject.toml
├─ requirements-dev.txt
├─ documents/
│  ├─ welltempsim_transition_plan.md
│  ├─ architecture_notes.md
│  └─ validation_cases.md
├─ config/
│  ├─ thermal_model_config.yaml
│  └─ well_geometry_catalog.yaml
├─ src/
│  └─ welltempsim/
│     ├─ __init__.py
│     ├─ app.py
│     ├─ units.py
│     ├─ config_loader.py
│     ├─ domain/
│     │  ├─ __init__.py
│     │  ├─ tubulars.py
│     │  ├─ well_construction.py
│     │  └─ profiles.py
│     ├─ simulation/
│     │  ├─ __init__.py
│     │  ├─ fluids.py
│     │  ├─ geometry_builder.py
│     │  ├─ radial_resistance.py
│     │  ├─ engine.py
│     │  └─ validation.py
│     ├─ ui/
│     │  ├─ __init__.py
│     │  ├─ main_window.py
│     │  ├─ controls.py
│     │  └─ presenters.py
│     └─ plotting/
│        ├─ __init__.py
│        ├─ thermal_plots.py
│        └─ well_schematic.py
├─ tests/
│  ├─ test_units.py
│  ├─ test_geometry_builder.py
│  ├─ test_radial_resistance.py
│  ├─ test_engine_regression.py
│  └─ test_config_loading.py
├─ notebooks/
├─ research/
└─ legacy/
   └─ well_temp_sim_reference.py
```

Notes:

- `src/` layout is recommended because it works well with packaging, testing, and GitHub CI
- `config/` keeps tracked YAML files out of the code package
- `legacy/` is optional, but useful if the frozen reference script is eventually copied into the
  new repo

## Recommended Module Boundaries

The cleanest split is into three major subsystems.

### 1. Domain And Geometry

Responsibilities:

- tubing and casing specifications
- unit conversion helpers
- nominal OD and `lb/ft` to ID conversion
- ordered casing program
- hole sections
- cement intervals
- derived well-construction summaries

Key objects:

- `TubularSpec`
- `CasingString`
- `OpenHoleSection`
- `WellConstruction`
- `GeometryProfile`

### 2. Simulation Core

Responsibilities:

- mud-property calculations
- axial transport model
- radial heat-transfer model
- timestep control
- state stepping and status reporting

Key objects:

- `FluidModel`
- `RadialResistanceProfile`
- `GeometryProfile`
- `WellboreState`
- `WellboreSimulationEngine`

### 3. UI And Plotting

Responsibilities:

- Qt widgets and forms
- state-to-UI presentation
- thermal profile plot
- history plot
- well schematic plot

Key objects:

- `MainWindow`
- `ThermalPlotController`
- `WellSchematicPlotter`

## Structural Changes Required In The Simulation

The most important change is this:

- the current engine stores scalar geometry plus a few depth masks
- the new engine needs a depthwise geometry profile derived from the full well construction

Today, the thermal model uses values like:

- one production casing ID
- one production casing OD
- one cased-hole diameter
- one open-hole diameter
- one casing shoe
- one cement top

That is enough for a single-string annulus-to-formation model, but it is not enough for the full
constructed well.

The new structure should introduce the following layers.

### A. Well Construction Model

This should hold the explicit well design:

- surface casing
- intermediate strings
- production casing
- associated hole sizes
- cement tops
- shoe depths
- outer annulus fill above cement top

This becomes the input data model.

### B. Geometry Builder

A new builder should transform `WellConstruction` into depthwise arrays:

- flow-path ID
- flow area
- hydraulic diameter
- perimeter
- local interval name
- local outer thermal stack

This is where the current depth masks should be replaced.

### C. Radial Resistance Builder

Instead of hand-coding:

- open hole
- water-filled cased interval
- cemented cased interval

the new app should assemble a list of radial layers at each depth, for example:

- annulus convection
- production casing steel
- external annulus fill around production casing
- intermediate casing steel
- external annulus fill around intermediate casing
- outer casing steel
- rock conduction

That layer stack is then reduced to `R_total(z)` and `U_form(z)`.

### D. Thermal Engine

The axial solver can initially stay close to the current model:

- one downward drill-pipe stream
- one upward annulus stream
- tank model

The first major change should be geometry-driven `U_form(z)`, not a complete rewrite of the PDEs.

This is the lowest-risk way to start integrating more realistic well construction.

## Phased Implementation Plan

### Phase 0. Freeze The Reference App

Objective:

- preserve `well_temp_sim.py` as the baseline reference

Actions:

- stop major feature development in the file
- record baseline cases and outputs
- document that the file is the frozen reference implementation

Deliverables:

- frozen reference script
- documented baseline cases

Exit criteria:

- the team agrees that new architecture work starts in `WellTempSim`, not in the old file

### Phase 1. Scaffold The New Repository

Objective:

- create the `WellTempSim` project structure without changing simulation behavior

Actions:

- create the folder structure shown above
- move configuration loading into dedicated modules
- move unit conversion helpers into `units.py`
- move geometry/catalog loading into `config_loader.py`
- move the current engine into `simulation/engine.py`
- move the Qt main window into `ui/main_window.py`

Deliverables:

- a module-based app that still behaves like the current reference build

Exit criteria:

- the new app launches
- the existing feature set still works
- no major behavioral regressions versus the reference build

### Phase 2. Introduce Formal Geometry Data Models

Objective:

- stop passing geometry around as loose scalar values

Actions:

- add dataclasses for tubulars, casing strings, and well construction
- parse `well_geometry_catalog.yaml` into formal objects
- build a validated `WellConstruction`
- keep the current thermal behavior while using the new data model internally

Deliverables:

- `WellConstruction` model
- geometry validation layer
- structured geometry builder inputs

Exit criteria:

- the app can represent the full casing program as structured objects
- the schematic uses the same objects as the UI summary

### Phase 3. Add A Depthwise Geometry Profile

Objective:

- derive thermal geometry from the full construction rather than fixed production-string values

Actions:

- build a `GeometryProfile(z)` from the well construction
- compute interval-by-interval flow geometry arrays
- compute derived fields such as:
  - annulus area
  - perimeter
  - hydraulic diameter
  - interval labels

Deliverables:

- reusable geometry-profile builder
- test coverage for geometry outputs

Exit criteria:

- profile arrays match simple known cases
- current single-string case can be reproduced through the new geometry builder

### Phase 4. Replace The Radial Heat-Loss Logic

Objective:

- compute `U_form(z)` from the full casing stack

Actions:

- implement a radial-layer representation
- assemble outer thermal layers by depth
- compute resistance contributions for:
  - annulus convection
  - casing steels
  - external annulus fills
  - cement
  - water
  - rock
- replace the current hard-coded cased/open-hole resistance logic

Deliverables:

- `radial_resistance.py`
- generic `R_total(z)` and `U_form(z)` calculation

Exit criteria:

- simple cases reproduce the current model within an acceptable tolerance
- multi-string cases produce sensible transitions at shoes and cement tops

### Phase 5. Couple The Full Construction Into The Thermal Solver

Objective:

- make the thermal solver use the full well-construction model consistently

Actions:

- remove legacy production-string-only assumptions from the engine
- ensure all interval-dependent geometry comes from `GeometryProfile`
- update status reporting to show interval-aware values

Deliverables:

- full-construction thermal model

Exit criteria:

- the solver no longer depends on legacy single-string geometry fields

### Phase 6. Validation And Calibration

Objective:

- confirm the new model is credible and stable

Actions:

- create validation cases from historical wells
- compare return temperature, bit temperature, and tank temperature against known data
- calibrate thermal parameters carefully
- document known error ranges and assumptions

Deliverables:

- validation report
- documented calibration assumptions

Exit criteria:

- the model is stable and produces defensible results on at least a small set of real wells

## Testing Strategy

Testing should be built in from the start.

### Unit tests

Focus on:

- unit conversions
- tubular ID calculations
- YAML parsing
- casing-string validation
- geometry-profile builder
- radial-resistance calculations

### Regression tests

Create locked cases for:

- reference single-string case
- reference water/cement/open-hole case
- a multi-string geometry case

These should compare:

- return temperature
- tank temperature
- bit temperature
- `U_form` by interval

### UI smoke tests

At minimum:

- app launches
- controls update the internal model
- plots render without exceptions

## Decisions To Keep Explicit

These decisions should be made intentionally during implementation.

1. What exactly is the flowing annulus path above each shoe?
   For most early phases, the flowing annulus should remain the production-casing annulus, while
   outer strings only affect the radial thermal path.

2. How is the space above cement top represented?
   It should be modeled explicitly as a fill material, starting with water, rather than as "no
   cement".

3. How much of the current solver should be preserved?
   Recommendation: preserve the axial two-stream solver initially and change the geometry/radial
   path first.

4. When should multi-section hydraulics be introduced?
   Recommendation: after the geometry-driven thermal integration is stable.

## Recommended Immediate Next Steps

1. Create the new `WellTempSim` repository or top-level app folder with `src/` layout.
2. Copy over the YAML files into a tracked `config/` directory.
3. Extract helpers, config loading, and the engine into modules without changing behavior.
4. Add baseline regression cases using outputs from the frozen reference script.
5. Start Phase 2 only after Phase 1 is stable.

## Summary

The safest path is:

- freeze `well_temp_sim.py`
- build `WellTempSim` as a new module-based app
- separate geometry from simulation
- replace scalar geometry with formal well-construction objects
- replace hard-coded radial logic with a generic radial-layer model
- validate each phase before moving on

That gives the project a clean architectural reset without losing the working knowledge already
captured in the current script.
