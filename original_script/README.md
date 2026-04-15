# Wellbore Thermal Simulator

`well_temp_sim.py` is a desktop Python application for exploring the thermal behavior of drilling fluid in a wellbore during both circulation and static soak periods. It couples a simple 1D wellbore heat-transfer model to a Qt user interface so you can vary geometry, flow rate, fluid system, and surface cooling, then inspect the temperature profile in the drill pipe, annulus, and surface tank.

The current focus is operational intuition rather than field certification. The model is designed to be physically interpretable, easy to modify, and good enough to compare trends such as:

- water-based mud versus synthetic-based mud
- changes in pipe and annulus geometry
- static versus circulating conditions
- the effect of a surface cooling package
- the effect of varying water content in a Saraline-based synthetic emulsion

## Project Status

The current script, [well_temp_sim.py](./well_temp_sim.py), should now be treated as the frozen
reference implementation for the work completed so far.

The planned successor app is `WellTempSim`, which will move the project to a cleaner module-based
architecture and support more realistic multi-string well geometry in the thermal model.

The formal transition and architecture plan is here:

- [WellTempSim Transition Plan](./documents/welltempsim_transition_plan.md)

## Features

- 1D temperature profile down the drill pipe and up the annulus
- geothermal background profile
- configurable surface formation temperature
- configurable geothermal gradient
- configurable true vertical depth
- configurable casing shoe depth
- configurable cement top depth
- surface tank temperature prediction
- static and circulating modes
- drill-pipe selection from a YAML catalog using nominal `OD` and `lb/ft`
- casing selection from a YAML catalog using nominal `OD` and `lb/ft`
- casing hole size from the YAML catalog for derived cement-sheath thickness
- bit-size selection from a YAML catalog using oilfield inch sizes
- multi-string well-construction schematic loaded from YAML
- configurable flow rate in `US gpm`
- configurable active surface tank volume in barrels
- configurable surface cooling duty
- selectable water-based mud or synthetic-based mud
- configurable synthetic emulsion composition with default `30% water / 70% Shell Saraline 185V`
- live display of effective mud density and specific heat capacity
- configurable simulation rate in `hours of simulated time per second`
- configurable internal solver timestep cap
- lower history plot with selectable temperature traces
- startup in `Synthetic-based mud` mode
- `Run Simulation`, pause/resume, and reset controls

The imperial geometry catalog is stored in:

- [well_geometry_catalog.yaml](./well_geometry_catalog.yaml)

It now contains both:

- the production-string dropdown options used by the thermal model
- a higher-level well-construction program used by the UI summary and schematic

The less frequently changed thermal-model defaults are stored in:

- [thermal_model_config.yaml](./thermal_model_config.yaml)

## Running The App

From the project folder:

```powershell
.\.venv\Scripts\python.exe .\well_temp_sim.py
```

The app opens in a ready state so you can review or change inputs before starting. Press `Run Simulation` to apply the current inputs, reset the state, and begin stepping the model.

You can then:

- run the model fast, for example at `1 h/s`, to move through several days quickly
- pause the simulation to inspect a transient
- reduce the rate for finer observation
- resume at a higher rate later

By default the geometry catalog opens with:

- drill pipe: `4 in, 12.9 lb/ft`
- casing: `7 5/8 in, 29.7 lb/ft`
- casing hole size: `9 1/2 in`
- bit size: `6 3/4 in`
- flow rate: `275 US gpm`

The thermal model config opens with:

- `TD = 5100 m TVD`
- `7 5/8 in` casing shoe at `4200 m TVD`
- cement top at `3200 m TVD`
- water-filled external annulus from surface to `3200 m TVD`
- cemented external annulus from `3200 m TVD` to the casing shoe

## Model Overview

The simulator treats the wellbore as two 1D thermal flow paths:

- the downward flow inside the drill pipe
- the upward return flow in the annulus

At each depth node the model accounts for:

- axial transport by circulation
- axial thermal dispersion or diffusion
- heat exchange between pipe fluid and annulus fluid
- heat exchange between annulus fluid and the surrounding formation

The surface tank is treated as a lumped, perfectly mixed control volume. Returned fluid is drawn from an active surface volume specified in barrels, then returned to that same active volume. Returned fluid adds or removes heat from the tank, ambient exchange pulls the tank toward the surface temperature, and an optional cooling duty removes heat.

## Thermodynamic Basis

### 1. Geothermal Profile

The formation temperature is prescribed as a linear geothermal gradient:

```text
T_geo(z) = T_surface + G * z
```

where:

- `T_surface` is the surface formation temperature
- `G` is the geothermal gradient
- `z` is depth

In the current implementation:

- `T_surface = 15 degC`
- `G = 2.7 degC / 100 m = 0.027 degC/m`
- `TD = 5100 m TVD`
- `Casing shoe = 4200 m TVD`
- `Cement top = 3200 m TVD`

### 2. Pipe And Annulus Energy Balance

The simulator uses a finite-difference approximation to a pair of 1D transient energy equations.

For the drill pipe:

```text
dT_pipe/dt = advection + axial dispersion + pipe-annulus heat transfer
```

For the annulus:

```text
dT_ann/dt = advection + axial dispersion + pipe-annulus heat transfer + annulus-formation heat transfer
```

In circulation:

- pipe advection is top to bottom
- annulus advection is bottom to top

In static mode:

- advection is turned off
- temperature evolves by diffusion-dominated equalization and formation exchange

### 3. Geometry-Dependent Areas And Perimeters

The user defines:

- drill-pipe nominal outside diameter and weight
- casing nominal outside diameter and weight
- cased hole diameter for the selected casing string
- open-hole bit size
- casing shoe depth
- cement top depth
- total depth `TD`

The simulator then computes separate annulus geometry for:

- the cased section from surface to the casing shoe
- the open-hole section from the casing shoe to TD

Within the cased section, the external annulus behind casing is split into:

- a water-filled interval from surface to cement top
- a cemented interval from cement top to the casing shoe

For both drill pipe and casing, the body ID is estimated from nominal OD and weight by treating the tubular body as a steel tube:

```text
A_steel = weight / rho_steel
ID_casing = sqrt(OD_casing^2 - 4 * A_steel / pi)
```

The simulation then uses:

```text
A_pipe = pi * ID_pipe^2 / 4
A_ann,cased  = pi * (ID_casing^2 - OD_pipe^2) / 4
A_ann,open   = pi * (ID_open^2 - OD_pipe^2) / 4
P_pipe = pi * OD_pipe
P_csg  = pi * ID_casing
P_open = pi * ID_open
D_h,cased = ID_casing - OD_pipe
D_h,open  = ID_open - OD_pipe
```

These values determine:

- fluid velocities
- Reynolds numbers
- approximate convective heat transfer coefficients
- coupling strength between the pipe and annulus

Because the open-hole section is typically smaller than the cased section, the return velocity generally increases below the casing shoe.

For the cased interval, the cement sheath is derived from the casing hole size and casing OD:

```text
t_cement = (D_hole - OD_casing) / 2
```

With the default `9 1/2 in` hole and `7 5/8 in` casing, this gives a radial cement thickness of about `23.8 mm`.

### 4. Flow And Convective Transport

If the pumps are on, the flow rate `Q` sets the average axial velocities:

```text
v_pipe = Q / A_pipe
v_ann,cased = Q / A_ann,cased
v_ann,open  = Q / A_ann,open
```

These velocities appear in the explicit advection terms and also influence the estimated internal heat-transfer coefficients through Reynolds and Nusselt numbers.

### 5. Pipe-Annulus Heat Transfer

The model estimates a pipe-side and annulus-side convection coefficient from a simple Nusselt correlation. It then combines them with a steel wall resistance to form an overall heat-transfer coefficient `U_pipe`.

Conceptually:

```text
1 / U_pipe = inner film resistance + pipe wall resistance + outer film resistance
```

The heat flux between the two streams scales with:

- `U_pipe`
- drill pipe outside perimeter
- temperature difference between the two streams

### 6. Annulus-Formation Heat Transfer

The annulus heat-loss model is now built from explicit thermal resistances rather than a single tuned cased/open-hole coefficient.

For the open-hole section:

```text
R_total,open = R_conv,annulus + R_cond,rock
```

For the water-filled cased interval:

```text
R_total,water-cased = R_conv,annulus + R_cond,steel + R_cond,water-gap + R_cond,rock
```

For the cemented cased interval:

```text
R_total,cased = R_conv,annulus + R_cond,steel + R_cond,cement + R_cond,rock
```

The simulator then converts the total radial resistance into an inner-area-based overall heat-transfer coefficient:

```text
U_form = 1 / (R_total * 2 * pi * r_wall)
```

This captures the key field behavior:

- open hole loses heat faster because the annulus is in direct contact with rock
- cased hole loses heat slower because the cement sheath acts as an insulator
- steel contributes very little resistance compared with cement and rock

The current implementation uses representative defaults of:

- steel conductivity: `45 W/m-K`
- cement conductivity: `1.5 W/m-K`
- water-gap conductivity: `0.60 W/m-K`
- rock conductivity: `2.5 W/m-K`
- cased rock radial depth: `1.0 m`
- open-hole rock radial depth: `10.0 m`

and a small open-hole roughness boost on annular convection during circulation.

These values are loaded from [thermal_model_config.yaml](./thermal_model_config.yaml) so they can be adjusted without editing the Python source.

### 7. Surface Tank Energy Balance

The surface tank is treated as a continuously stirred tank reactor:

```text
m_tank * cp * dT_tank/dt = heat_from_return + ambient_exchange - cooling_power
```

where:

- `heat_from_return` is driven by the difference between returned annulus temperature and tank temperature
- `ambient_exchange = UA_tank * (T_surface - T_tank)`
- `cooling_power` is a user-imposed heat removal term

This makes it possible to study the effect of a surface cooling system on both:

- tank temperature
- recirculated inlet temperature to the drill pipe

The active tank volume is user-defined in `bbl`, while the solver converts it internally to `m^3`. The app also reports:

- active tank volume
- wellbore fluid volume
- total active system volume
- approximate wellbore circulation time
- approximate tank turnover time

## Fluid Models

### Water-Based Mud

The water-based mud option uses a single effective fluid with:

- density that decreases modestly with temperature
- heat capacity that increases slightly with temperature
- thermal conductivity representative of an aqueous drilling fluid
- viscosity that decreases with temperature

This is still a bulk-property model, but it gives a reasonable thermal contrast against synthetic fluids.

### Synthetic-Based Mud Using Water And Saraline 185V

The synthetic option is modeled as a water-in-oil or mixed emulsion made from:

- water
- Shell Saraline 185V represented as a synthetic paraffinic base oil

The user sets the water content as a volume fraction. The default is:

```text
30% water / 70% Saraline 185V
```

### Why Heat Capacity Is Mass Weighted

Specific heat capacity is an energy-per-unit-mass quantity. If the mud composition is specified by volume ratio, the physically consistent way to combine component heat capacities is:

1. convert each component volume fraction into a component mass using its density
2. compute mass fractions
3. compute effective heat capacity as a mass-weighted average

That is:

```text
m_water = phi_water * rho_water
m_oil   = phi_oil * rho_oil
w_water = m_water / (m_water + m_oil)
w_oil   = m_oil   / (m_water + m_oil)
cp_mix  = w_water * cp_water + w_oil * cp_oil
```

This is what the simulator does internally.

### Component Property Assumptions

The synthetic base oil is represented using broadly reasonable engineering assumptions rather than a proprietary lab correlation.

Water:

- `rho_water` near `998 kg/m^3` at room temperature
- `cp_water = 4180 J/kg-K`
- `k_water = 0.60 W/m-K`

Saraline 185V surrogate:

- `rho_oil` near `780 kg/m^3` at room temperature
- `cp_oil` centered near `2000 J/kg-K`
- `k_oil = 0.13 W/m-K`

The oil heat capacity assumption is consistent with the user-specified general range:

- `1800 to 2200 J/kg-K`

The code uses a nominal temperature-dependent oil heat capacity:

```text
cp_oil = 2000 + 2 * (T - 20)
```

This keeps the synthetic fluid in the requested range over a practical drilling-fluid temperature band.

### Other Mixed Properties

The simulator also computes approximate effective properties for the synthetic emulsion:

- density by volume-weighted averaging
- thermal conductivity by volume-weighted averaging
- viscosity by logarithmic mixing

These are practical engineering approximations, not a full emulsion rheology package.

## Numerical Method

The model uses:

- a 1D depth grid
- explicit time stepping
- finite differences for advection and diffusion-like terms

At each time step:

1. bulk fluid properties are updated from the current average fluid temperature
2. geometry-based velocities and heat-transfer coefficients are recalculated
3. the pipe and annulus temperatures are advanced across all depth nodes
4. the surface tank temperature is updated

The explicit scheme is easy to understand and modify, though it is not as unconditionally stable as an implicit solver. For this reason the app uses moderate time steps and multiple substeps per GUI refresh.

### Time Scaling And Robustness

The UI exposes a simulation rate in:

```text
hours of simulated time / second of wall-clock time
```

This is intentionally separate from the solver's internal timestep.

On each GUI timer tick the application:

1. measures elapsed wall-clock time
2. converts that into a target amount of simulated time
3. advances the model using many internal substeps
4. limits each substep by:
   - the user-selected `Max solver dt`
   - an internally estimated stable timestep based on the current advection, diffusion, and tank-response time scales

This makes the control robust because the user can request faster progression without forcing the explicit solver to take a single unstable giant timestep.

## Python Implementation

The application is contained in a single file:

- [well_temp_sim.py](./well_temp_sim.py)

This single-file structure is now considered a completed reference stage rather than the target
long-term architecture. The planned module-based successor is documented in
[documents/welltempsim_transition_plan.md](./documents/welltempsim_transition_plan.md).

The code is organized around two main classes.

### `WellboreSimulationEngine`

This class contains the physics and state:

- grid definition
- geothermal profile
- current temperatures in the pipe, annulus, and tank
- geometry
- operating conditions
- mud-property calculations
- transport-coefficient calculations
- time integration

Important methods:

- `set_geometry(...)`
  Applies drill pipe and casing dimensions and computes areas and perimeters.
- `set_operating_conditions(...)`
  Applies flow rate, cooling duty, mud type, and synthetic water fraction.
- `get_mud_properties(reference_temp)`
  Returns effective density, heat capacity, conductivity, and viscosity.
- `get_transport_terms()`
  Recomputes velocities, Reynolds numbers, transfer coefficients, and dispersion terms.
- `step(dt)`
  Advances the thermal state by one time step.
- `get_status()`
  Returns values used by the GUI, including `cp` and `rho`.

### `MainWindow`

This class contains the Qt user interface:

- geometry controls
- fluid and cooling controls
- simulation state buttons
- status labels
- the Matplotlib plot

Important GUI elements:

- mud type selector
- synthetic water fraction input
- drill-pipe selector loaded from YAML
- casing selector loaded from YAML
- bit-size selector loaded from YAML
- flow-rate input
- cooling-duty input
- history-trace checkboxes
- circulation/static toggle
- pause/resume toggle
- simulation-rate control
- maximum solver-timestep control
- reset button

The UI refresh loop is driven by a `QTimer`, which repeatedly advances the simulation and redraws the plot.

## User Inputs

The main configurable parameters are:

- `Surface temp (degC)`
- `Gradient (degC/100m)`
- `TD (m TVD)`
- `Casing shoe (m TVD)`
- `Cement top (m TVD)`
- `Drill pipe`
- `Casing`
- `Bit size`
- `Mud type`
- `SBM water (% vol)`
- `Flow rate (US gpm)`
- `Active tank (bbl)`
- `Cooling duty (kW)`

The synthetic water-fraction control is only relevant when `Synthetic-based mud` is selected.

The full casing program shown in the schematic is also loaded from [well_geometry_catalog.yaml](./well_geometry_catalog.yaml). In the current version, the extra surface and intermediate strings are diagrammed in the UI but are not yet coupled into the thermal solver.

At startup:

- the mud system defaults to `Synthetic-based mud`
- the profile defaults to `15 degC` surface temperature, `2.7 degC/100m` geothermal gradient, `TD = 5100 m TVD`, `casing shoe = 4200 m TVD`, and `cement top = 3200 m TVD`
- the drill pipe defaults to `4 in, 12.9 lb/ft`
- the geometry defaults to casing `7 5/8 in, 29.7 lb/ft` and bit size `6 3/4 in`
- the flow rate defaults to `275 US gpm`
- the active surface tank defaults to about `314.5 bbl` (`50 m^3`)
- the simulation does not advance until `Run Simulation` is pressed

## Outputs

The application reports:

- geothermal temperature profile
- drill-pipe temperature profile
- annulus temperature profile
- surface tank temperature
- annulus return temperature
- bit crossover temperature
- active tank volume
- wellbore volume
- total active system volume
- wellbore circulation time
- tank turnover time
- derived cement-sheath thickness
- cased-hole and open-hole annulus areas
- cased-hole and open-hole annulus velocities
- cased-hole and open-hole heat-transfer coefficients
- effective density
- effective specific heat capacity
- pipe and annulus velocities
- approximate overall heat-transfer coefficients
- a time-history plot for:
  - surface inlet temperature
  - annulus return temperature
  - tank temperature
  - bit temperature

## Assumptions And Limitations

This model is intentionally simplified. Important limitations include:

- no pressure dependence of mud properties
- no cuttings transport or solids loading model
- no frictional or mechanical heat generation
- no segmentation into collars, BHA, tool joints, or multiple casing strings
- no transient radial conduction model for the formation
- no explicit emulsion inversion, brine salinity, or emulsifier chemistry
- no non-Newtonian rheology model
- no calibration to Shell product data sheets or field measurements

For engineering screening and software prototyping this is often acceptable. For design or field decision support, the model should be calibrated and extended.

## Suggested Next Improvements

If you want to make the simulator more realistic, the most valuable next steps are:

1. add section-by-section well geometry and casing strings
2. add open-hole intervals and different formation gradients by depth
3. model pump friction and downhole mechanical heating
4. add solids weighting and non-Newtonian rheology
5. separate the tank system into active, reserve, and cooler circuits
6. validate the synthetic fluid properties against product data or lab measurements
7. replace the explicit solver with an implicit or semi-implicit scheme

## Development Notes

The simulator uses:

- `PySide6` for the GUI
- `Matplotlib` for plotting
- `NumPy` for vectorized numerical work

The application forces Matplotlib to use the same Qt binding as the UI:

```python
os.environ.setdefault("QT_API", "pyside6")
```

This avoids mixed-Qt binding issues on Windows.
