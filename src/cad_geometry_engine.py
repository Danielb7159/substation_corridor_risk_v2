import json
import math
from pathlib import Path
import ezdxf


def build_substation_cad(
    spacing_x: float = 24.0,
    row_gap_y: float = 34.0,
    out_dxf: str = "output/substation_v2_layout.dxf",
    out_json: str = "output/cad_v2_geometry.json",
) -> dict:
    yard_w, yard_d = 160.0, 110.0
    corridor_len, corridor_w = 80.0, 36.0
    corridor_y0 = 37.0

    # 6 bays across 2 sections: TX-01..TX-03 in Section A (lower row), TX-04..TX-06 in Section B (upper row)
    bay_specs = [
        {"bay_id": "TX-01", "section": "SEC-A", "col": 0, "row": 0, "w": 10.0, "d": 12.0, "mva": 40.0, "mw": 31.0, "clr": 5.5, "feeder": "FDR-01"},
        {"bay_id": "TX-02", "section": "SEC-A", "col": 1, "row": 0, "w": 10.0, "d": 12.0, "mva": 40.0, "mw": 30.5, "clr": 5.5, "feeder": "FDR-02"},
        {"bay_id": "TX-03", "section": "SEC-A", "col": 2, "row": 0, "w": 10.0, "d": 12.0, "mva": 45.0, "mw": 34.0, "clr": 5.5, "feeder": "FDR-03"},
        {"bay_id": "TX-04", "section": "SEC-B", "col": 0, "row": 1, "w": 10.0, "d": 12.0, "mva": 40.0, "mw": 29.5, "clr": 5.5, "feeder": "FDR-04"},
        {"bay_id": "TX-05", "section": "SEC-B", "col": 1, "row": 1, "w": 10.0, "d": 12.0, "mva": 45.0, "mw": 33.5, "clr": 5.5, "feeder": "FDR-05"},
        {"bay_id": "TX-06", "section": "SEC-B", "col": 2, "row": 1, "w": 10.0, "d": 12.0, "mva": 45.0, "mw": 32.0, "clr": 5.5, "feeder": "FDR-06"},
    ]

    start_x = 24.0
    row0_y = 22.0
    trench_main_y = row0_y + 12.0 + (row_gap_y - 12.0) * 0.5

    bays = []
    trenches = []
    total_trench_m = 0.0

    # Main east-west bus/trench spine
    spine_x0, spine_x1 = 18.0, start_x + 2 * spacing_x + 12.0
    spine_len = round(spine_x1 - spine_x0, 2)
    trenches.append({
        "trench_id": "TR-MAIN",
        "kind": "MAIN_SPINE",
        "x0": spine_x0,
        "y0": trench_main_y,
        "x1": spine_x1,
        "y1": trench_main_y,
        "length_m": spine_len,
    })
    total_trench_m += spine_len

    for spec in bay_specs:
        x0 = round(start_x + spec["col"] * spacing_x, 2)
        y0 = round(row0_y + spec["row"] * row_gap_y, 2)
        x1 = round(x0 + spec["w"], 2)
        y1 = round(y0 + spec["d"], 2)
        cx = round(x0 + spec["w"] * 0.5, 2)
        cy = round(y0 + spec["d"] * 0.5, 2)

        clr = spec["clr"]
        env = {
            "x0": round(x0 - clr, 2),
            "y0": round(y0 - clr, 2),
            "x1": round(x1 + clr, 2),
            "y1": round(y1 + clr, 2),
        }

        # Spur trench from bay center to main spine
        spur_len = round(abs(trench_main_y - cy), 2)
        spur_id = f"TR-{spec['bay_id']}"
        trenches.append({
            "trench_id": spur_id,
            "kind": "BAY_SPUR",
            "bay_id": spec["bay_id"],
            "x0": cx,
            "y0": cy,
            "x1": cx,
            "y1": trench_main_y,
            "length_m": spur_len,
        })
        total_trench_m += spur_len

        bays.append({
            **spec,
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "cx": cx,
            "cy": cy,
            "trench_spur_m": spur_len,
            "clearance_envelope": env,
        })

    # Pairwise envelope overlap & clearance audit
    overlaps = []
    min_edge_gap_m = None
    for i in range(len(bays)):
        for j in range(i + 1, len(bays)):
            a, b = bays[i], bays[j]
            ea, eb = a["clearance_envelope"], b["clearance_envelope"]

            ov_x = min(ea["x1"], eb["x1"]) - max(ea["x0"], eb["x0"])
            ov_y = min(ea["y1"], eb["y1"]) - max(ea["y0"], eb["y0"])

            # Physical pad gap (outside clearance envelopes)
            pad_dx = max(0.0, max(a["x0"] - b["x1"], b["x0"] - a["x1"]))
            pad_dy = max(0.0, max(a["y0"] - b["y1"], b["y0"] - a["y1"]))
            edge_gap = round(math.hypot(pad_dx, pad_dy) if (pad_dx > 0 and pad_dy > 0) else max(pad_dx, pad_dy), 2)
            if min_edge_gap_m is None or edge_gap < min_edge_gap_m:
                min_edge_gap_m = edge_gap

            if ov_x > 0.0 and ov_y > 0.0:
                ix0, iy0 = round(max(ea["x0"], eb["x0"]), 2), round(max(ea["y0"], eb["y0"]), 2)
                ix1, iy1 = round(min(ea["x1"], eb["x1"]), 2), round(min(ea["y1"], eb["y1"]), 2)
                overlaps.append({
                    "pair": f"{a['bay_id']}-{b['bay_id']}",
                    "bay_a": a["bay_id"],
                    "bay_b": b["bay_id"],
                    "overlap_x_m": round(ov_x, 2),
                    "overlap_y_m": round(ov_y, 2),
                    "pad_edge_gap_m": edge_gap,
                    "box": {"x0": ix0, "y0": iy0, "x1": ix1, "y1": iy1},
                })

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    layers = {
        "01_BOUNDARY": 7,
        "02_TRANSFORMER_BAYS": 3,
        "03_CORRIDOR_PATHS": 5,
        "04_CABLE_TRENCHES": 4,
        "05_SAFETY_CLEARANCE": 2,
        "08_BAY_LABELS": 6,
        "09_CLEARANCE_AUDIT": 1,
    }
    for name, color in layers.items():
        lyr = doc.layers.add(name)
        lyr.color = color

    def add_rect(x0, y0, x1, y1, layer):
        msp.add_lwpolyline(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            close=True,
            dxfattribs={"layer": layer},
        )

    # Yard & outgoing corridor
    add_rect(0.0, 0.0, yard_w, yard_d, "01_BOUNDARY")
    add_rect(yard_w, corridor_y0, yard_w + corridor_len, corridor_y0 + corridor_w, "03_CORRIDOR_PATHS")
    msp.add_line(
        (spine_x1, trench_main_y),
        (yard_w + corridor_len - 5.0, corridor_y0 + corridor_w * 0.5),
        dxfattribs={"layer": "03_CORRIDOR_PATHS"},
    )

    # Trenches
    for tr in trenches:
        msp.add_line(
            (tr["x0"], tr["y0"]),
            (tr["x1"], tr["y1"]),
            dxfattribs={"layer": "04_CABLE_TRENCHES"},
        )

    # Bays, clearance envelopes, and labels
    for b in bays:
        add_rect(b["x0"], b["y0"], b["x1"], b["y1"], "02_TRANSFORMER_BAYS")
        env = b["clearance_envelope"]
        add_rect(env["x0"], env["y0"], env["x1"], env["y1"], "05_SAFETY_CLEARANCE")
        txt = msp.add_text(
            f"{b['bay_id']} ({b['mva']:.0f}MVA/{b['mw']:.1f}MW) [{b['feeder']}]",
            height=1.6,
            dxfattribs={"layer": "08_BAY_LABELS"},
        )
        txt.set_placement((b["x0"], b["y1"] + 1.2))

    # Clearance violation markers if any
    for ov in overlaps:
        bx = ov["box"]
        add_rect(bx["x0"], bx["y0"], bx["x1"], bx["y1"], "09_CLEARANCE_AUDIT")
        msp.add_line((bx["x0"], bx["y0"]), (bx["x1"], bx["y1"]), dxfattribs={"layer": "09_CLEARANCE_AUDIT"})
        msp.add_line((bx["x0"], bx["y1"]), (bx["x1"], bx["y0"]), dxfattribs={"layer": "09_CLEARANCE_AUDIT"})

    dxf_path = Path(out_dxf)
    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)

    summary = {
        "project": "substation_corridor_risk_v2",
        "dxf_file": str(dxf_path).replace("\\", "/"),
        "spacing_x_m": spacing_x,
        "row_gap_y_m": row_gap_y,
        "yard_dimensions_m": {"width": yard_w, "depth": yard_d},
        "corridor_dimensions_m": {"length": corridor_len, "width": corridor_w, "y0": corridor_y0},
        "bay_count": len(bays),
        "total_rated_mva": round(sum(b["mva"] for b in bays), 2),
        "total_peak_mw": round(sum(b["mw"] for b in bays), 2),
        "total_trench_length_m": round(total_trench_m, 2),
        "min_pad_edge_gap_m": min_edge_gap_m,
        "clearance_overlap_count": len(overlaps),
        "clearance_overlaps": overlaps,
        "bays": bays,
        "trenches": trenches,
    }

    json_path = Path(out_json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = build_substation_cad()
    print(
        f"CAD v2 built | Bays: {res['bay_count']} | Peak MW: {res['total_peak_mw']} | "
        f"Trench: {res['total_trench_length_m']}m | Min Pad Gap: {res['min_pad_edge_gap_m']}m | "
        f"Clearance Overlaps: {res['clearance_overlap_count']}"
    )
    for ov in res["clearance_overlaps"]:
        print("  OVERLAP:", ov["pair"], "X:", ov["overlap_x_m"], "m, Y:", ov["overlap_y_m"], "m")
