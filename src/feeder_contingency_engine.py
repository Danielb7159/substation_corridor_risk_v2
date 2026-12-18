import json
from pathlib import Path
import ezdxf


def run_feeder_contingency(
    cad_json_path: str = "output/cad_v2_geometry.json",
    in_dxf_path: str = "output/substation_v2_layout.dxf",
    out_dxf_path: str = "output/substation_v2_routed.dxf",
    out_json_path: str = "output/feeder_contingency_v2.json",
    overload_threshold_pct: float = 95.0,
) -> dict:
    cad = json.loads(Path(cad_json_path).read_text(encoding="utf-8"))
    bays = cad["bays"]

    # Feeder capacities (MW) paired with bay peak loads (MW)
    feeder_caps = {
        "FDR-01": 36.0,
        "FDR-02": 36.0,
        "FDR-03": 38.0,
        "FDR-04": 36.0,
        "FDR-05": 38.0,
        "FDR-06": 38.0,
    }

    feeders = []
    for b in bays:
        fid = b["feeder"]
        cap = feeder_caps.get(fid, round(b["mva"] * 0.9, 2))
        load = round(b["mw"], 2)
        util_pct = round((load / cap) * 100.0, 2) if cap > 0 else 0.0
        feeders.append({
            "feeder_id": fid,
            "bay_id": b["bay_id"],
            "section": b["section"],
            "capacity_mw": cap,
            "normal_load_mw": load,
            "normal_utilization_pct": util_pct,
            "overloaded_normal": util_pct > overload_threshold_pct,
            "exit_x": b["x1"],
            "exit_y": b["cy"],
        })

    # N-1 contingency: drop one feeder at a time, share its load proportionally across remaining capacity
    n1_cases = []
    worst_n1_util_pct = 0.0
    n1_violation_count = 0

    for lost in feeders:
        lost_id = lost["feeder_id"]
        lost_load = lost["normal_load_mw"]
        survivors = [f for f in feeders if f["feeder_id"] != lost_id]
        rem_cap_total = sum(s["capacity_mw"] for s in survivors)

        post_states = []
        max_case_util = 0.0
        case_overloads = []

        for s in survivors:
            share_mw = lost_load * (s["capacity_mw"] / rem_cap_total) if rem_cap_total > 0 else 0.0
            new_load = round(s["normal_load_mw"] + share_mw, 2)
            new_util = round((new_load / s["capacity_mw"]) * 100.0, 2)
            is_over = new_util > overload_threshold_pct
            if new_util > max_case_util:
                max_case_util = new_util
            if is_over:
                case_overloads.append(s["feeder_id"])
            post_states.append({
                "feeder_id": s["feeder_id"],
                "capacity_mw": s["capacity_mw"],
                "post_load_mw": new_load,
                "post_utilization_pct": new_util,
                "overloaded": is_over,
            })

        if max_case_util > worst_n1_util_pct:
            worst_n1_util_pct = max_case_util
        if case_overloads:
            n1_violation_count += 1

        n1_cases.append({
            "outage_feeder_id": lost_id,
            "lost_load_mw": lost_load,
            "max_post_utilization_pct": max_case_util,
            "overloaded_feeders": case_overloads,
            "post_feeder_states": post_states,
        })

    # Add feeder corridor routing to DXF
    doc = ezdxf.readfile(in_dxf_path)
    msp = doc.modelspace()
    if "06_FEEDER_CORRIDOR" not in doc.layers:
        lyr = doc.layers.add("06_FEEDER_CORRIDOR")
        lyr.color = 4

    yard_w = cad["yard_dimensions_m"]["width"]
    corr_x1 = yard_w + cad["corridor_dimensions_m"]["length"] - 4.0
    for idx, f in enumerate(feeders):
        lane_y = cad["corridor_dimensions_m"]["y0"] + 4.0 + idx * 5.2
        msp.add_lwpolyline(
            [(f["exit_x"], f["exit_y"]), (yard_w + 12.0, lane_y), (corr_x1, lane_y)],
            close=False,
            dxfattribs={"layer": "06_FEEDER_CORRIDOR"},
        )

    out_dxf = Path(out_dxf_path)
    out_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_dxf)

    total_cap = round(sum(f["capacity_mw"] for f in feeders), 2)
    total_load = round(sum(f["normal_load_mw"] for f in feeders), 2)
    avg_norm_util = round(sum(f["normal_utilization_pct"] for f in feeders) / len(feeders), 2)
    norm_overloads = sum(1 for f in feeders if f["overloaded_normal"])

    summary = {
        "source_cad": str(Path(in_dxf_path)).replace("\\", "/"),
        "routed_dxf": str(out_dxf).replace("\\", "/"),
        "overload_threshold_pct": overload_threshold_pct,
        "feeder_count": len(feeders),
        "total_feeder_capacity_mw": total_cap,
        "total_normal_load_mw": total_load,
        "avg_normal_utilization_pct": avg_norm_util,
        "normal_overload_count": norm_overloads,
        "worst_n1_utilization_pct": worst_n1_util_pct,
        "n1_violation_case_count": n1_violation_count,
        "feeders": feeders,
        "n1_contingencies": n1_cases,
    }

    out_json = Path(out_json_path)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_feeder_contingency()
    print(
        f"Feeder & N-1 complete | Feeders: {res['feeder_count']} | "
        f"Avg Normal Util: {res['avg_normal_utilization_pct']}% | "
        f"Normal Overloads: {res['normal_overload_count']} | "
        f"Worst N-1 Util: {res['worst_n1_utilization_pct']}% | "
        f"N-1 Violation Cases: {res['n1_violation_case_count']}"
    )
