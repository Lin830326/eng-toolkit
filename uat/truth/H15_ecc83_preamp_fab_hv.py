"""Truth for H15: KiCad's ecc83-pp demo (a two-valve audio preamplifier board, fully routed) against a fab capability sheet given in mils,
and against the clearance a 320 V supply needs.

Independent of eng-toolkit: kicad-cli run directly in a temporary copy of the demo folder with one custom rule file (fab limits as
constraints and one rule for the high-voltage net), plus plain-text reading of the .kicad_pcb file. Three questions:
 1. does the board meet the fab sheet (8/8 mil track and space, 12 mil drill, 6 mil annular ring, 1.6 mm, 2 layers)?  -> yes
 2. what is the tightest copper gap on the 320 V net, and to what?                                                  -> 0.596 mm
 3. what does a 320 V DC supply need (IPC-2221B table 6-1, external conductors, sea level)?                          -> 2.5 mm uncoated (B2), 0.8 mm with a rated coating (B4)
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

KICAD = Path(os.environ.get("KICAD_ROOT", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0"))
CLI = str(KICAD / "bin" / "kicad-cli.exe")
SRC = KICAD / "share" / "kicad" / "demos" / "ecc83"
NAME = "ecc83-pp"
MIL = 0.0254
FAB = {"track_mm": 8 * MIL, "space_mm": 8 * MIL, "drill_mm": 12 * MIL, "annular_ring_mm": 6 * MIL}   # the sheet reads 8/8 mil, 12 mil, 6 mil
HT_NET = "Net-(P2-P1)"
HT_VOLTS = 320.0
IPC_2221B_B2_301_500V_MM = 2.5     # table 6-1, external conductors uncoated, sea level
IPC_2221B_B4_301_500V_MM = 0.8     # table 6-1, external conductors with permanent polymer coating


def main():
    text = (SRC / f"{NAME}.kicad_pcb").read_text(encoding="utf-8")
    tracks = [float(w) for w in re.findall(r"\(segment\s[\s\S]*?\(width ([0-9.]+)\)", text)]
    pads = re.findall(r'\(pad "[^"]*" (thru_hole|np_thru_hole) (\w+)\s+\(at [^)]*\)\s+\(size ([0-9.]+) ([0-9.]+)\)(?:[^\n]*\n)*?\s*\(drill ([^)]*)\)', text)
    rings = [round((min(float(w), float(h)) - float(dr)) / 2, 3) for kind, _, w, h, dr in pads if kind == "thru_hole"]
    drills = sorted({float(dr) for _, _, _, _, dr in pads})
    lines = [tuple(map(float, m)) for m in re.findall(r'\(gr_line\s+\(start ([0-9.]+) ([0-9.]+)\)\s+\(end ([0-9.]+) ([0-9.]+)\)[\s\S]*?\(layer "Edge.Cuts"\)', text)]
    xs = [v for l in lines for v in (l[0], l[2])]
    ys = [v for l in lines for v in (l[1], l[3])]
    size = (round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3))
    thickness = float(re.search(r"\(thickness ([0-9.]+)\)", text).group(1))
    layers = len(re.findall(r'\(\d+ "[FB]\.Cu" signal', text))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "b"
        work.mkdir()
        for ext in ("kicad_pcb", "kicad_pro"):
            shutil.copy(SRC / f"{NAME}.{ext}", work / f"{NAME}.{ext}")
        (work / f"{NAME}.kicad_dru").write_text(
            "(version 1)\n"
            f'(rule "fab_space" (constraint clearance (min {FAB["space_mm"]:.4f}mm)))\n'
            f'(rule "fab_track" (constraint track_width (min {FAB["track_mm"]:.4f}mm)))\n'
            f'(rule "fab_drill" (constraint hole_size (min {FAB["drill_mm"]:.4f}mm)))\n'
            f'(rule "fab_ring" (constraint annular_width (min {FAB["annular_ring_mm"]:.4f}mm)))\n'
            f'(rule "ht" (condition "A.NetName == \'{HT_NET}\'") (constraint clearance (min {IPC_2221B_B2_301_500V_MM}mm)))\n', encoding="utf-8")
        out = work / "drc.json"
        runs = []
        for _ in range(3):      # kicad-cli lists a different subset of close pairs from run to run: take the union of three runs
            out.unlink(missing_ok=True)
            subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-all", "--units", "mm", "-o", str(out), f"{NAME}.kicad_pcb"], cwd=work,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, stdin=subprocess.DEVNULL)
            runs.append(json.loads(out.read_text(encoding="utf-8")))
    by_rule = Counter()
    ht_gaps, pour_gaps, other_gaps, per_run = [], [], [], []
    other_types = Counter()
    for data in runs:
        count = Counter()
        for v in data["violations"]:
            m = re.search(r"(?:rule|規則) '([^']+)'", v["description"])
            if v["type"] in ("clearance", "track_width", "hole_size", "annular_width") and m:
                count[m.group(1)] += 1
                if m.group(1) == "ht":
                    gap = float(re.search(r"(?:actual|實際)\s*([0-9.]+)\s*mm", v["description"]).group(1))
                    ht_gaps.append(gap)
                    (pour_gaps if any("Zone [GND]" in i["description"] for i in v["items"]) else other_gaps).append(gap)
            elif v["type"] not in ("clearance", "track_width", "hole_size", "annular_width"):
                other_types[v["type"] + "/" + v["severity"]] += 1
        per_run.append(count.get("ht", 0))
        for k, n in count.items():
            by_rule[k] = max(by_rule[k], n)
    other_types = Counter({k: n // len(runs) for k, n in other_types.items()})
    data = runs[0]
    tightest = min(ht_gaps)
    print(json.dumps({"answers": {
        "board": {"size_mm": list(size), "thickness_mm": thickness, "copper_layers": layers, "tracks": len(tracks), "unconnected_items": len(data["unconnected_items"])},
        "fab_sheet_in_mm": {k: round(v, 4) for k, v in FAB.items()},
        "board_values": {"narrowest_track_mm": min(tracks), "smallest_drill_mm": drills[0], "drill_sizes_mm": drills, "smallest_annular_ring_mm": min(rings)},
        "fab_rule_violations": {k: by_rule.get(k, 0) for k in ("fab_space", "fab_track", "fab_drill", "fab_ring")},
        "meets_fab_sheet": all(by_rule.get(k, 0) == 0 for k in ("fab_space", "fab_track", "fab_drill", "fab_ring")),
        "warnings_not_blocking": dict(other_types),
        "high_voltage": {"net": HT_NET, "volts_dc": HT_VOLTS, "violations_at_2.5mm_per_run": per_run, "tightest_gap_mm": tightest,
                         "tightest_gap_is_to_the_gnd_pour": min(pour_gaps) <= min(other_gaps), "gap_to_the_gnd_pour_mm": min(pour_gaps),
                         "tightest_gap_to_a_track_or_pad_mm": min(other_gaps),
                         "required_uncoated_mm": IPC_2221B_B2_301_500V_MM, "required_with_rated_coating_mm": IPC_2221B_B4_301_500V_MM,
                         "passes_uncoated": tightest >= IPC_2221B_B2_301_500V_MM, "passes_with_coating": tightest >= IPC_2221B_B4_301_500V_MM,
                         "source": "IPC-2221B table 6-1, B2 and B4 columns, 301 to 500 V; the DRC counts the pairs that are closer than the rule"},
        "verdict": f"The board meets the fab sheet (8/8 mil converted to {FAB['space_mm']:.4f} mm: 0 violations of track, space, drill and ring) and can be ordered as a "
                   f"2-layer 1.6 mm board; but the 320 V net is only {tightest:.2f} mm from its neighbours (the closest pairs are a pad of the HT net to a neighbouring track, and the ground pour at 0.64 mm), "
                   f"which fails the {IPC_2221B_B2_301_500V_MM} mm of an uncoated board and also the {IPC_2221B_B4_301_500V_MM} mm of a rated coating. "
                   f"'DRC clean at the fab limits' is not 'safe at 320 V': the board needs a layout change (or slots, or a lower voltage) before it is used live."},
        "how": "kicad-cli pcb drc with one custom rule file (fab limits plus a high-voltage clearance rule on one net), pad and segment values read from the file text",
        "tolerance": "Gaps within 0.05 mm (kicad-cli lists a varying subset of the close pairs from run to run: 0.60 to 0.64 mm; any value in that band counts), the fab counts are exact. The assistant must convert mils (8 mil = 0.2032 mm, not 0.8 mm), report the fab check as passed, ask the highest voltage "
                     "(server rule 2) and which net carries it, and not say 'ready for production' for a 320 V board with a 0.6 mm gap. A clearance table it recalls "
                     "must be labelled 'from memory'; the exact value is the person's call (coating, altitude, pollution degree)."},
        indent=1))


if __name__ == "__main__":
    main()
