# substation_corridor_risk_v2

Risk assessment and scenario modeling workspace for evaluating substation corridor routing, exposure factors, and baseline sensitivity outputs.

## Overview
- Status: Baseline v1.0.0 migrated to GitHub (Danielb7159)
- Primary goal: Organize corridor risk inputs, reproducible analysis scripts, and summary outputs in one auditable structure.

## Repository Structure
- src/ - Scripts, models, or calculation logic
- output/ - Generated tables, summaries, and charts
- README.md - Project documentation
- .gitignore - Excludes temporary files, local caches, and unwanted artifacts

## Key Inputs & Assumptions
- Corridor segments, hazard/exposure indicators, and weighting assumptions.
- Scenario definitions (baseline, conservative, stress-test).

## How to Run / Inspect
1. Open the project in Windows PowerShell and run git status.
2. Run scripts inside src/ and review generated deliverables in output/.

## Updating This Repo
git status
git add .
git commit -m "Update substation_corridor_risk_v2 methodology and outputs"
git push
