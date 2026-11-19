#!/usr/bin/env python3
"""Заповнює колонку ticket у spec/traceability.csv з docs/plan/tickets.csv.

  python3 docs/plan/tools/update_trace.py
Для кожної вимоги перелічуються тікети Test, Feature, Documentation, Verification
та Gate, у полі reqs яких вимога вказана явно або діапазоном (REQ-F-010..026).
Тікети, що посилаються на «усі REQ», не перелічуються (T-01, G-00, T-22, G-05).
"""
import csv, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
trace_p = ROOT / "spec/traceability.csv"
rows = list(csv.DictReader(trace_p.open(encoding="utf-8"), delimiter=";"))
reqs = [r["req_id"] for r in rows]
tickets = list(csv.DictReader((ROOT / "docs/plan/tickets.csv").open(encoding="utf-8"), delimiter=";"))
ORDER = {"Addendum": 0, "Test": 1, "Gate": 2, "Feature": 3, "Documentation": 4, "Verification": 5}

def expand(field):
    out = set()
    for tok in field.split():
        m = re.fullmatch(r"(REQ-(?:F|IF|NF))-(\d{3})\.\.(\d{3})", tok)
        if m:
            p, a, b = m.group(1), int(m.group(2)), int(m.group(3))
            out |= {x for x in reqs if x.startswith(p + "-") and a <= int(x[-3:]) <= b}
        elif tok in reqs:
            out.add(tok)
    return out

for r in rows:
    ts = [t for t in tickets if r["req_id"] in expand(t["reqs"]) and t["type"] in ORDER]
    ts.sort(key=lambda t: (ORDER[t["type"]], t["id"]))
    r["ticket"] = " ".join(t["id"] for t in ts)

with trace_p.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter=";", lineterminator="\n")
    w.writeheader(); w.writerows(rows)
print("\n".join(f"{r['req_id']:<11} {r['ticket']}" for r in rows))
