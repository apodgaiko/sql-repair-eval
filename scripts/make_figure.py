"""Render the frozen K1 summary using only Python's standard library."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, RULE = "#142b40", "#435c70", "#d7e0e7"
GATES = {"V": "#526578", "P": "#0067a5", "J": "#b74810"}
OUTCOMES = [
    ("win", "Gold only", "#006e68", "white"),
    ("both_pass", "Both", "#a8d8ef", INK),
    ("neither_pass", "Neither", "#f5bd56", INK),
    ("inverted", "Bug only", "#8b4e8c", "white"),
]
FAMILIES = {
    "latest_valid_checkpoint": "Checkpoints",
    "out_of_order_retries": "Retries",
    "as_of_assignment_joins": "As-of joins",
    "overlapping_maintenance": "Maintenance",
    "integer_allocation_reversals": "Allocation",
    "reviewer_quorum_revisions": "Quorum",
}


def render(data):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1400 1040",
                     width="1400", height="1040", role="img",
                     **{"aria-labelledby": "title desc"})
    ET.SubElement(svg, "title", id="title").text = "K1 paired decisions on public-passing SQL"
    ET.SubElement(svg, "desc", id="desc").text = (
        "Probe checks have higher strict utility. The pointwise judge has higher fallback "
        "utility. Both paired differences include zero in their 95% intervals.")
    group = ET.SubElement(svg, "g", **{"font-family": "Arial, Helvetica, sans-serif"})

    def rect(x, y, w, h, color):
        ET.SubElement(group, "rect", x=str(x), y=str(y), width=str(w), height=str(h), fill=color)

    def text(x, y, value, size=20, color=INK, weight=400, anchor="start"):
        ET.SubElement(group, "text", x=str(x), y=str(y), fill=color,
                      **{"font-size": str(size), "font-weight": str(weight),
                         "text-anchor": anchor}).text = str(value)

    def line(x1, y1, x2, y2, color=RULE, width=1):
        ET.SubElement(group, "line", x1=str(x1), y1=str(y1), x2=str(x2), y2=str(y2),
                      stroke=color, **{"stroke-width": str(width)})

    def count(cell):
        return f"{cell['numerator']}/{cell['denominator']}"

    rect(0, 0, 1400, 1040, "white")
    text(42, 48, f"K1    /    {data['K']} CONSTRUCTED SQL PAIRS", 18, MUTED, 700)
    caught, lost = (data["J"][m]["numerator"] - data["P"][m]["numerator"]
                    for m in ("bug_catch", "gold_false_reject"))
    text(42, 99, f"The judge caught {caught} more bugs and rejected {lost} more valid queries", 36, INK, 700)
    text(42, 139, "V   Public checks only          P   Generated probe checks          J   Pointwise judge", 22, MUTED)
    line(42, 164, 1358, 164)
    line(770, 188, 770, 962)

    text(42, 211, "A    Chance of shipping a valid query", 27, INK, 700)
    text(42, 246, "Dots show mean utility. Lines show 95% bootstrap intervals.", 20, MUTED)
    x, width = 203, 420
    for tick in (0, 25, 50, 75, 100):
        at = x + width*tick/100
        text(at, 288, f"{tick}%", 18, MUTED, anchor="middle")
        line(at, 303, at, 522, "#99a9b7" if tick == 50 else RULE)
    for i, rule in enumerate(("strict", "fallback")):
        start = 320+129*i
        text(42, start+39, rule.capitalize(), 21, INK, 700)
        for j, (gate, color) in enumerate(GATES.items()):
            y = start+31*j
            value = data["V"]
            text(161, y+7, gate, 20, color, 700, "middle")
            if gate != "V":
                value = data[gate][rule]
                # V is exactly 0.5 in every bootstrap sample. Adding it back
                # translates each paired G−V interval without changing its width.
                ci = data["contrasts"][rule][gate+"-V"]["ci"]
                a, b = (x + (data["V"]+bound)*width for bound in ci)
                line(a, y, b, y, color, 4)
                for pos in (a, b):
                    line(pos, y-7, pos, y+7, color, 3)
            ET.SubElement(group, "circle", cx=str(x+value*width), cy=str(y), r="8", fill=color)
            text(730, y+7, f"{value:.2%}", 20, color, 700, "end")
    line(42, 413, 735, 413)
    text(42, 573, "Which candidates passed?", 24, INK, 700)
    text(728, 573, "8 pairs per family", 18, MUTED, anchor="end")
    for left, (_, name, color, _) in zip((42, 220, 354, 526), OUTCOMES):
        rect(left, 596, 18, 18, color)
        text(left+26, 612, name, 19)
    assert data["strata"].keys() == FAMILIES.keys()
    for i, (family, name) in enumerate(FAMILIES.items()):
        y = 645 + i*55
        group_data = data["strata"][family]
        text(42, y+17, name, 20)
        for shift, gate in ((0, "P"), (23, "J")):
            text(192, y+shift+6, gate, 17, GATES[gate], 700, "middle")
            pos = 216
            for key, _, color, label in OUTCOMES:
                n = group_data[gate]["counts"][key]
                if n:
                    w = 512*n/group_data["K"]
                    rect(pos, y+shift-10, w-1, 20, color)
                    text(pos+w/2, y+shift+6, n, 17, label, 700, "middle")
                    pos += w

    text(807, 211, "B    What each grader trades off", 27, INK, 700)
    text(807, 246, "Each bar spans 0–100%. Counts show the denominator.", 19, MUTED)
    for i, (metric, label) in enumerate((("bug_catch", "Bugs caught"),
                                         ("gold_false_reject", "Valid queries rejected"),
                                         ("precision", "Valid among accepted queries"))):
        y = 303+i*140
        text(807, y, label, 22, INK, 700)
        for j, gate in enumerate("PJ"):
            cell = data[gate][metric]
            yy = y+36+j*37
            text(817, yy+7, gate, 20, GATES[gate], 700, "middle")
            rect(843, yy-10, 324, 20, "#e9eff3")
            rect(843, yy-10, 324*cell["rate"], 20, GATES[gate])
            text(1253, yy+7, count(cell), 19, MUTED, anchor="end")
            text(1358, yy+7, f"{cell['rate']:.1%}", 20, INK, 700, "end")
    line(807, 704, 1358, 704)
    text(807, 747, "Why valid queries failed", 24, INK, 700)
    audit = data["probe_audit"]["explained"]
    text(807, 799, count(audit), 32, GATES["P"], 700)
    text(919, 786, "P rejections had a wrong expected row.", 20, INK, 700)
    text(919, 815, "The Python reference exposes the error.", 20, MUTED)
    text(807, 892, count(data["J"]["gold_false_reject"]), 32, GATES["J"], 700)
    text(919, 879, "Valid queries got a FAIL verdict from J.", 20, INK, 700)
    text(919, 908, "The verdict gives no reason to audit.", 20, MUTED)
    line(42, 976, 1358, 976)
    text(42, 1014, "When neither passes, strict scoring gives zero and fallback chooses at random. Both P − J intervals include zero.", 21, MUTED)
    ET.indent(svg)
    return ET.tostring(svg, encoding="utf-8", xml_declaration=True) + b"\n"


if __name__ == "__main__":
    source = ROOT/"results/k1_live/k1_summary.json"
    output = ROOT/"figures/k1_paired_decisions.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(render(json.loads(source.read_bytes())))
