# MIRACA

[MIRACA](https://miraca-project.eu) (Multi-hazard Infrastructure Risk Assessment
for Climate Adaptation) is a research project building an evidence-based decision
support toolkit that meets real world demands.

This project has received funding from the European Union’s Horizon Europe research
programme under grant agreement No 101004174.

---

## Use Case 5 — Flooding and Landslides in Slovenia

### Objective

UC5 focuses on analyzing the impact of landslides and climate change-driven flooding
on the reliability of Slovenia's power and gas networks. Slovenia faces increasingly
frequent extreme weather events, such as droughts and floods, due to climate change,
which poses significant risks to its energy systems.

### What the notebook does

[`book/Use_Case_5_v1.ipynb`](book/Use_Case_5_v1.ipynb) evaluates the vulnerability of
Slovenia's electricity transmission system to single and compound natural hazards,
using a full [pandapower](https://www.pandapower.org/) model of the national grid
(191 buses, 282 lines, 91 generators, 212 loads). Hazard footprints follow historical
events, with intensities deliberately amplified to represent plausible future
conditions under a changing climate. It runs three scenarios and compares them:

1. **Flooding**: major historical Sava River floods in the upper (Radovljica, 1926),
   middle (Litija, 2023) and lower (Čatež ob Savi, 2010) corridors. A scenario is
   selected (`upper` / `middle` / `lower`, or `all` for a three-region worst case);
   substations within a 5 km hazard zone are taken out of service.
2. **Landslide**: a chosen substation (default `ZELEZNIKI`, in the Alpine Selška
   valley) fails as a single point of failure, at the same hour as the flood.
3. **Compound hazard**: flood and landslide together. In the default setting (upper
   Sava flood + Železniki) the two events cut off Bohinj, which each event alone
   leaves supplied, so the compound impact exceeds the sum of the single events.

Each grid state is solved hour by hour with a **DC optimal power flow (DC OPF)**. The
intact network is mapped once; each scenario is shown as one map of the change in line
loading compared with the intact network, with the hazard zone shaded and disconnected
elements in black (`show_power_flow=True` also plots the resulting power flow). A
summary table per scenario reports energy not supplied and indirect losses caused by
the hazard (relative to the intact network over the same hours), generation cost,
maximum line loading, the share of national load and generation lost, and the number
of buses, lines, loads and generators out, including those cut off from supply. A
final section compares the three scenarios side by side.

### Repository structure

```
book/
  Use_Case_5_v1.ipynb    the main analysis notebook
src/                     simulation and plotting modules
inputs/
  pickle_files/          pandapower network and load profiles
  geodata_files/         river, region and country-boundary geometries
environment.yaml         conda environment specification
```

### Getting started

1. Create and activate the environment:
   ```bash
   conda env create -f environment.yaml
   conda activate miraca
   ```
2. Open `book/Use_Case_5_v1.ipynb` with the **miraca** kernel and run the cells top to
   bottom. Use the marked cells to choose the flooding scenario and landslide
   substation.

Running the notebook (re)generates the git-ignored `DC_OPF_results_*.xlsx` files.
