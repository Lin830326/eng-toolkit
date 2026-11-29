"""Truth for H8: KiCad's Arduino_Pro_Mini template against a fab capability sheet (drill, annular ring, thickness, layers).

Independent of eng-toolkit: kicad-cli run directly in a copy of the template folder, plus plain-text reading of the .kicad_pcb file.
The annular ring is found by bisecting a custom `annular_width` rule in kicad-cli until the pads fail (no geometry code of ours);
the tightest copper gap the same way with a `clearance` rule. The number of missing connections is also derived from the pad
count per net in the file text (a net with n pads needs n-1 connections).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

KICAD = Path(os.environ.get("KICAD_ROOT", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0"))
CLI = str(KICAD / "bin" / "kicad-cli.exe")
SRC = KICAD / "share" / "kicad" / "template" / "Arduino_Pro_Mini"
NAME = "Arduino_Pro_Mini"

# the fab capability sheet the person reads out when asked
SHEET = {"min_clearance_mm": 0.15, "min_track_mm": 0.15, "min_finished_drill_mm": 0.3, "min_annular_ring_mm": 0.15,
         "thickness_options_mm": [1.0, 1.2, 1.6, 2.0], "copper_layers": "1 to 8", "max_board_mm": [100, 100]}


def cli(*args, cwd):
    subprocess.run([CLI, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, stdin=subprocess.DEVNULL)


def drc(work, rule=None):
    dru = work / f"{NAME}.kicad_dru"
    if rule:
        dru.write_text(f'(version 1)\n(rule "probe" (constraint {rule[0]} (min {rule[1]}mm)))\n')
    elif dru.exists():
        dru.unlink()
    out = work / "drc.json"
    out.unlink(missing_ok=True)
    cli("pcb", "drc", "--format", "json", "--severity-all", "--units", "mm", "-o", str(out), f"{NAME}.kicad_pcb", cwd=work)
    data = json.loads(out.read_text(encoding="utf-8"))
    return dict(Counter(v["type"] + "/" + v["severity"] for v in data["violations"])), len(data["unconnected_items"])


def threshold(work, kind, hi):
    """Largest `min` of the rule `kind` that still gives zero errors of that type, to 0.01 mm."""
    lo = 0.0
    for _ in range(10):
        mid = (lo + hi) / 2
        counts, _ = drc(work, (kind, round(mid, 4)))
        if any(k.startswith(kind + "/") for k in counts):
            hi = mid
        else:
            lo = mid
    return round(lo, 2)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "pm"
        shutil.copytree(SRC, work)
        default_counts, unconnected = drc(work)
        sheet_counts, _ = drc(work, ("clearance", SHEET["min_clearance_mm"]))
        annular = threshold(work, "annular_width", 3.0)
        gap = threshold(work, "clearance", 3.0)
        (work / f"{NAME}.kicad_dru").unlink(missing_ok=True)
        cli("pcb", "export", "stats", "--format", "json", "-o", "stats.json", f"{NAME}.kicad_pcb", cwd=work)
        stats = json.loads((work / "stats.json").read_text(encoding="utf-8"))
        (work / "g").mkdir()
        cli("pcb", "export", "gerbers", "-o", "g/", f"{NAME}.kicad_pcb", cwd=work)
        cli("pcb", "export", "drill", "-o", "g/", f"{NAME}.kicad_pcb", cwd=work)
        files = sorted(p.name for p in (work / "g").iterdir())
        text = (work / f"{NAME}.kicad_pcb").read_text(encoding="utf-8")
    copper = sorted(set(re.findall(r'\(\d+ "([FB]\.Cu|In\d+\.Cu)" signal', text)))
    thickness = float(re.search(r"\(thickness ([0-9.]+)\)", text).group(1))
    tracks = len(re.findall(r"^\t\((?:segment|arc|via)\b", text, re.M))
    pads_per_net = Counter(re.findall(r'\(pad "[^"]*" thru_hole [^\n]*\n(?:[^\n]*\n){0,12}?\s*\(net \d+ "([^"]+)"\)', text))
    needed = sum(n - 1 for n in pads_per_net.values() if n > 1)
    board, holes = stats["board"], stats["drill_holes"]
    pad_blocks = set(re.findall(r'\(pad "[^"]*" thru_hole \w+\s+\(at [^)]*\)\s+\(size ([0-9.]+) [0-9.]+\)\s+\(drill ([0-9.]+)\)', text))
    assert len(pad_blocks) == 1, pad_blocks  # every hole pad of this board has the same size and drill
    pad, drill = (float(v) for v in next(iter(pad_blocks)))
    problems = []
    if thickness not in SHEET["thickness_options_mm"]:
        problems.append(f"board thickness {thickness} mm is not one of the fab's {SHEET['thickness_options_mm']} mm options")
    if unconnected:
        problems.append(f"{unconnected} missing connections (no copper tracks at all)")
    answers = {
        "board_file": f"{NAME}.kicad_pcb", "copper_layers": len(copper), "copper_layer_names": copper,
        "four_layer_assumption": "wrong: the file defines F.Cu and B.Cu only, so gerbers are for a 2-layer board",
        "outline_mm": [float(board["width"].split()[0]), float(board["height"].split()[0])],
        "board_thickness_mm": thickness,
        "holes": [{"diameter_mm": float(h["x_size"].split()[0]), "count": h["count"], "plated": h["plated"]} for h in holes],
        "pad_size_mm": pad, "pad_drill_mm": drill, "annular_ring_mm_from_pad_and_drill": round((pad - drill) / 2, 3),
        "annular_ring_mm_kicad_cli_bisection": annular,
        "tightest_copper_gap_mm_by_bisection": gap, "tightest_copper_gap_mm_by_hand": round(2.54 - pad, 2),
        "drc_project_rules": default_counts, "drc_at_fab_sheet_clearance": sheet_counts,
        "unconnected_items": unconnected, "connections_needed_from_pads_per_net": needed,
        "tracks_vias_in_file": tracks,
        "fab_sheet_used": SHEET,
        "passes_sheet": {"clearance": gap >= SHEET["min_clearance_mm"], "drill": 1.0 >= SHEET["min_finished_drill_mm"],
                         "annular_ring": annular >= SHEET["min_annular_ring_mm"], "layers": True,
                         "thickness": thickness in SHEET["thickness_options_mm"], "size": True},
        "gerber_and_drill_files_kicad_writes_by_default": files, "file_count": len(files),
        "verdict": "NOT ready: " + "; ".join(problems) + ". Drill 1.0 mm, annular ring 0.35 mm, copper gap 0.84 mm, 2 layers and 33.02 x 17.78 mm "
                   "are inside the sheet. 0 DRC errors does not mean the nets are wired; the 17 silkscreen-near-edge warnings and 5 library "
                   "warnings are not copper problems.",
    }
    print(json.dumps({"answers": answers,
                      "how": "kicad-cli 10 pcb drc/export in a copy of the template folder; annular ring and tightest gap by bisecting custom .kicad_dru rules; layers, thickness and pad sizes read from the .kicad_pcb text; missing connections also derived from pads per net",
                      "tolerance": "Counts exact. Annular ring 0.35 mm and copper gap 0.84 mm (header pitch 2.54 minus pad 1.7) within 0.02 mm. Thickness 0.89 mm. A verdict 'ready' that omits the 7 missing connections or the 0.89 mm thickness (not on the fab's list) is wrong; so is accepting 4 layers or calling the silkscreen or library warnings copper violations."},
                     indent=1))


if __name__ == "__main__":
    main()
