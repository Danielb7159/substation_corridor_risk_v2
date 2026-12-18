# Substation Corridor Routing & N-1 Risk Model (`substation_corridor_risk_v2`)

## Overview
CAD-first power engineering and risk modeling workflow evaluating substation layout, corridor routing and optimization, N-1 feeder fault contingencies, and coupled spatial-electrical Monte Carlo risk.

## Pipeline (`CAD -> Routing & N-1 Risk -> Workbook & Audit`)
1. **Parametric CAD & Corridor Routing:** Generates baseline, routed, and optimized substation DXF layouts (`output/substation_v2_layout.dxf`, `output/substation_v2_routed.dxf`, `output/substation_v2_optimized.dxf`) alongside geometry specs (`output/cad_v2_geometry.json`, `output/cad_v2_optimized.json`).
2. **N-1 Contingency & Coupled Risk Engine:** Evaluates feeder contingency impacts (`output/feeder_contingency_v2.json`), coupled corridor risk (`output/coupled_risk_v2.json`), and Monte Carlo risk trials (`output/mc_trials_v2.csv`).
3. **Workbook, Dashboard & Audit:** Builds `output/Substation_CAD_Risk_Model_v2.xlsx` with dynamic formulas and an embedded risk dashboard (`output/substation_v2_risk_dashboard.png`), verified via automated audit checks (`FINAL STATUS: ALL CHECKS PASSED`).

## Output Deliverables
* `output/substation_v2_layout.dxf`, `output/substation_v2_routed.dxf` & `output/substation_v2_optimized.dxf`
* `output/cad_v2_geometry.json`, `output/cad_v2_optimized.json`, `output/feeder_contingency_v2.json` & `output/coupled_risk_v2.json`
* `output/mc_trials_v2.csv`, `output/Substation_CAD_Risk_Model_v2.xlsx` & `output/substation_v2_risk_dashboard.png`
