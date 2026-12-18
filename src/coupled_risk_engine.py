import csv
import json
import math
from pathlib import Path
from cad_geometry_engine import build_substation_cad
from feeder_contingency_engine import run_feeder_contingency


def compute_topology_multiplier(cad: dict, cont: dict, target_gap_m: float = 10.0) -> tuple[float, dict]:
    overlap_penalty = 0.04 * cad["clearance_overlap_count"]
    gap_shortfall = max(0.0, target_gap_m - float(cad["min_pad_edge_gap_m"]))
    gap_penalty = 0.005 * gap_shortfall

    trench_ratio = float(cad["total_trench_length_m"]) / 168.0
    trench_factor = max(0.95, 1.0 + 0.03 * (trench_ratio - 1.0))

    n1_excess = max(0.0, float(cont["worst_n1_utilization_pct"]) - float(cont["overload_threshold_pct"]))
    n1_penalty = 0.015 * cont["n1_violation_case_count"] + 0.0015 * n1_excess

    mult = round(trench_factor * (1.0 + overlap_penalty + gap_penalty + n1_penalty), 6)
    breakdown = {
        "trench_factor": round(trench_factor, 6),
        "overlap_penalty": round(overlap_penalty, 6),
        "gap_penalty": round(gap_penalty, 6),
        "n1_penalty": round(n1_penalty, 6),
        "combined_multiplier": mult,
    }
    return mult, breakdown


def simulate_cholesky_opex(trials: int = 10000, seed: int = 42) -> list[float]:
    # Deterministic LCG + Box-Muller + 4x4 Cholesky correlation for [OPEX, Load, Civil, Fault]
    state = seed & 0xFFFFFFFF

    def rand_u() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return max(1e-12, state / 4294967296.0)

    def rand_z() -> float:
        u1 = rand_u()
        u2 = rand_u()
        return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)

    # Lower-triangular Cholesky matrix L for target correlation:
    # [[1.0, 0.0, 0.0, 0.0],
    #  [0.5, 0.866, 0.0, 0.0],
    #  [0.4, 0.2, 0.8944, 0.0],
    #  [0.3, 0.45, 0.15, 0.8292]]
    L = [
        [1.0, 0.0, 0.0, 0.0],
        [0.5, 0.866025, 0.0, 0.0],
        [0.4, 0.2, 0.894427, 0.0],
        [0.3, 0.45, 0.15, 0.829156],
    ]

    base_opex = 5_850_000.0
    sim_totals = []
    for _ in range(trials):
        z = [rand_z() for _ in range(4)]
        c = [sum(L[i][j] * z[j] for j in range(i + 1)) for i in range(4)]
        f_opex = math.exp(0.11 * c[0] - 0.006)
        f_load = math.exp(0.09 * c[1] - 0.004)
        f_civil = math.exp(0.08 * c[2] - 0.003)
        f_fault = math.exp(0.14 * c[3] - 0.010)
        trial_kes = base_opex * (0.45 * f_opex + 0.20 * f_load + 0.15 * f_civil + 0.20 * f_fault)
        sim_totals.append(round(trial_kes, 2))
    return sim_totals


def risk_metrics(values: list[float]) -> dict:
    s = sorted(values)
    n = len(s)
    mean_val = sum(s) / n
    idx_95 = min(n - 1, int(0.95 * n))
    var_95 = s[idx_95]
    tail = s[idx_95:]
    cvar_95 = sum(tail) / len(tail) if tail else var_95
    return {
        "mean_kes": round(mean_val, 2),
        "var_95_kes": round(var_95, 2),
        "cvar_95_kes": round(cvar_95, 2),
    }


def main() -> None:
    cad_base = json.loads(Path("output/cad_v2_geometry.json").read_text(encoding="utf-8"))
    cont_base = json.loads(Path("output/feeder_contingency_v2.json").read_text(encoding="utf-8"))

    mult_base, breakdown_base = compute_topology_multiplier(cad_base, cont_base)
    raw_trials = simulate_cholesky_opex(trials=10000, seed=42)
    coupled_base_trials = [round(v * mult_base, 2) for v in raw_trials]
    metrics_base = risk_metrics(coupled_base_trials)

    # Candidate de-risked layout & feeder capacity upgrade (spacing_x=28m, row_gap_y=38m -> larger gap, zero N-1 violations)
    cad_opt = build_substation_cad(
        spacing_x=28.0,
        row_gap_y=38.0,
        out_dxf="output/substation_v2_optimized.dxf",
        out_json="output/cad_v2_optimized.json",
    )
    # Re-run baseline CAD so output/substation_v2_layout.dxf & output/cad_v2_geometry.json stay intact
    build_substation_cad()

    # Evaluate upgraded feeder capacity (48 MW each -> 288 MW total) on the same 190.5 MW normal load
    cont_opt = dict(cont_base)
    opt_feeders = []
    for f in cont_base["feeders"]:
        new_cap = 48.0
        new_util = round((f["normal_load_mw"] / new_cap) * 100.0, 2)
        opt_feeders.append({**f, "capacity_mw": new_cap, "normal_utilization_pct": new_util, "overloaded_normal": False})

    worst_opt_n1 = 0.0
    opt_n1_violations = 0
    for lost in opt_feeders:
        rem_cap = sum(x["capacity_mw"] for x in opt_feeders if x["feeder_id"] != lost["feeder_id"])
        case_max = 0.0
        for s in opt_feeders:
            if s["feeder_id"] == lost["feeder_id"]:
                continue
            post_load = s["normal_load_mw"] + lost["normal_load_mw"] * (s["capacity_mw"] / rem_cap)
            post_util = round((post_load / s["capacity_mw"]) * 100.0, 2)
            case_max = max(case_max, post_util)
        worst_opt_n1 = max(worst_opt_n1, case_max)
        if case_max > cont_base["overload_threshold_pct"]:
            opt_n1_violations += 1

    cont_opt.update({
        "feeders": opt_feeders,
        "total_feeder_capacity_mw": round(sum(x["capacity_mw"] for x in opt_feeders), 2),
        "avg_normal_utilization_pct": round(sum(x["normal_utilization_pct"] for x in opt_feeders) / len(opt_feeders), 2),
        "worst_n1_utilization_pct": round(worst_opt_n1, 2),
        "n1_violation_case_count": opt_n1_violations,
    })

    mult_opt, breakdown_opt = compute_topology_multiplier(cad_opt, cont_opt)
    coupled_opt_trials = [round(v * mult_opt, 2) for v in raw_trials]
    metrics_opt = risk_metrics(coupled_opt_trials)

    # Save trial sample/full CSV
    csv_path = Path("output/mc_trials_v2.csv")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["trial", "uncoupled_kes", "baseline_coupled_kes", "optimized_coupled_kes"])
        for idx, (u, b, o) in enumerate(zip(raw_trials, coupled_base_trials, coupled_opt_trials), start=1):
            writer.writerow([idx, u, b, o])

    out_payload = {
        "baseline": {
            "multiplier": mult_base,
            "breakdown": breakdown_base,
            "risk_metrics": metrics_base,
            "worst_n1_utilization_pct": cont_base["worst_n1_utilization_pct"],
            "n1_violation_case_count": cont_base["n1_violation_case_count"],
        },
        "optimized": {
            "multiplier": mult_opt,
            "breakdown": breakdown_opt,
            "risk_metrics": metrics_opt,
            "worst_n1_utilization_pct": cont_opt["worst_n1_utilization_pct"],
            "n1_violation_case_count": cont_opt["n1_violation_case_count"],
            "optimized_dxf": "output/substation_v2_optimized.dxf",
        },
        "cvar_95_reduction_kes": round(metrics_base["cvar_95_kes"] - metrics_opt["cvar_95_kes"], 2),
    }

    Path("output/coupled_risk_v2.json").write_text(json.dumps(out_payload, indent=2), encoding="utf-8")
    print(
        f"Coupled Risk v2 complete | Baseline Mult: {mult_base} (CVaR95: {metrics_base['cvar_95_kes']:,.2f} KES) -> "
        f"Optimized Mult: {mult_opt} (CVaR95: {metrics_opt['cvar_95_kes']:,.2f} KES) | "
        f"CVaR95 Savings: {out_payload['cvar_95_reduction_kes']:,.2f} KES"
    )


if __name__ == "__main__":
    main()
