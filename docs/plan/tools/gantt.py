#!/usr/bin/env python3
"""Календарний план: діаграма Ганта (PNG + Mermaid) і граф залежностей (DOT/PNG).

  python3 docs/plan/tools/gantt.py
Тривалість тікета = max(agent_days, human_hours / CAP), як у plan_check.py.
Виконані тікети (status=Done) показуються на їхні фактичні дати; решта
розраховується від START (перший робочий день після PLAN-GATE).
"""
import csv, datetime as dt, subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/plan"
CAP = 2.0
START = dt.date(2026, 11, 23)                 # понеділок після PLAN-GATE
DONE_DATES = {"T-01": "2026-11-19", "ADD-001": "2026-11-20", "G-00": "2026-11-20"}

T = {r["id"]: r for r in csv.DictReader((OUT / "tickets.csv").open(encoding="utf-8"), delimiter=";")}
dur = {n: max(float(t["agent_days"]), float(t["human_hours"]) / CAP) for n, t in T.items()}
deps = {n: [d for d in t["depends_on"].split() if d in T and T[d]["status"] != "Done"] for n, t in T.items()}
todo = [n for n in T if T[n]["status"] != "Done"]

order, seen = [], set()
def visit(n):
    if n in seen: return
    seen.add(n)
    for d in deps[n]: visit(d)
    order.append(n)
for n in todo: visit(n)
ES, EF = {}, {}
for n in order:
    ES[n] = max((EF[d] for d in deps[n]), default=0.0); EF[n] = ES[n] + dur[n]
end = max(EF.values())
succ = defaultdict(list)
for n in todo:
    for d in deps[n]: succ[d].append(n)
LS = {}
for n in reversed(order):
    LS[n] = min((LS[s] for s in succ[n]), default=end) - dur[n]
crit = {n for n in todo if abs(LS[n] - ES[n]) < 1e-9}

def wd(x):
    """Робочий день із дробовою частиною → дата (вихідні пропускаються)."""
    d, k = START, int(x)
    while k:
        d += dt.timedelta(days=1)
        if d.weekday() < 5: k -= 1
    return d

# ---------- PNG Ганта ----------
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
COL = {"Specification": "#8c8c8c", "Addendum": "#b07aa1", "Documentation": "#76b7b2", "Test": "#4e79a7",
       "Feature": "#59a14f", "Verification": "#edc948", "Validation": "#f28e2b", "Gate": "#e15759"}
rows = [n for n in T if T[n]["status"] == "Done"] + sorted(order, key=lambda n: (ES[n], n))
fig, ax = plt.subplots(figsize=(15, 0.36 * len(rows) + 1.6))
for i, n in enumerate(rows):
    t = T[n]
    if t["status"] == "Done":
        x0, w = -2.0 + (0.5 if n != "T-01" else 0), 0.5
        ax.barh(i, w, left=x0, color=COL[t["type"]], alpha=0.45, hatch="//", edgecolor="black", linewidth=0.4)
    elif t["type"] == "Gate":
        ax.scatter(EF[n], i, marker="D", s=90, color=COL["Gate"], edgecolor="black", linewidth=1.6 if n in crit else 0.5, zorder=3)
        ax.plot([ES[n], EF[n]], [i, i], color=COL["Gate"], lw=3, alpha=0.5)
    else:
        ax.barh(i, dur[n], left=ES[n], color=COL[t["type"]], edgecolor="black", linewidth=1.8 if n in crit else 0.4)
for i, n in enumerate(rows):
    for d in deps.get(n, []):
        if d in EF:
            j = rows.index(d)
            ax.annotate("", xy=(ES[n], i), xytext=(EF[d], j),
                        arrowprops=dict(arrowstyle="->", lw=0.5, color="#888", connectionstyle="angle,angleA=0,angleB=90,rad=0"))
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([f"{n}  {T[n]['title'][:52] + ("…" if len(T[n]["title"]) > 52 else "")}" for n in rows], fontsize=8)
ax.invert_yaxis()
ticks = list(range(-2, int(end) + 2))
ax.set_xticks(ticks)
ax.set_xticklabels(["19.11", "20.11"] + [wd(x).strftime("%d.%m") for x in ticks[2:]], rotation=60, fontsize=7.5)
ax.set_xlim(-2.2, end + 0.8); ax.grid(axis="x", color="#ddd", lw=0.6); ax.set_axisbelow(True)
ax.axvline(0, color="black", lw=0.8, ls="--"); ax.text(0.05, -0.9, "старт реалізації 23.11", fontsize=8)
for k, s in enumerate(["Етап 1", "Етап 2", "Етап 3", "Етап 4"]): pass
ax.set_xlabel("Робочі дні (вихідні пропущено). Жирна рамка — критичний шлях; ромб — Gate; заштриховано — виконано")
ax.set_title(f"Календарний план TeamTasks v1.0: {START:%d.%m.%Y} – {wd(end):%d.%m.%Y} ({end:.1f} роб. дн.)", fontsize=11)
ax.legend(handles=[Patch(color=c, label=k) for k, c in COL.items()], loc="lower left", fontsize=8, ncol=4)
plt.tight_layout(); plt.savefig(OUT / "gantt.png", dpi=130)

# ---------- Mermaid Ганта для plan.md ----------
names = {"1": "Етап 1 — фундамент, автентифікація, користувачі", "2": "Етап 2 — проєкти, завдання, статуси",
         "3": "Етап 3 — дошка, коментарі, НФВ-тести", "4": "Етап 4 — документація, верифікація, валідація"}
lines = ["```mermaid", "gantt", "    title Календарний план TeamTasks v1.0", "    dateFormat YYYY-MM-DD",
         "    axisFormat %d.%m", "    excludes weekends", "    section Етап 0 — специфікація і план"]
for n in ["T-01", "ADD-001", "G-00"]:
    lines.append(f"    {n} {T[n]['type']} :done, {n.replace('-', '')}, {DONE_DATES[n]}, 1d")
for s in "1234":
    lines.append(f"    section {names[s]}")
    for n in sorted([n for n in order if T[n]["stage"] == s], key=lambda n: ES[n]):
        tags = (["crit"] if n in crit else []) + (["milestone"] if T[n]["type"] == "Gate" else [])
        d = max(1, round(dur[n])) if T[n]["type"] != "Gate" else 0
        tag = ", ".join(tags + [n.replace("-", "")])
        lines.append(f"    {n} {T[n]['type']} :{tag}, {wd(ES[n] if T[n]['type'] != 'Gate' else EF[n]):%Y-%m-%d}, {d}d")
lines.append("```")
plan = (OUT / "plan.md").read_text(encoding="utf-8")
b, e = "<!-- GANTT:BEGIN (генерується tools/gantt.py) -->\n", "<!-- GANTT:END -->"
i, j = plan.index(b) + len(b), plan.index(e)
(OUT / "plan.md").write_text(plan[:i] + "\n".join(lines) + "\n" + plan[j:], encoding="utf-8")

# ---------- граф залежностей ----------
dot = ["digraph deps {", '  rankdir=LR; node [shape=box, style="rounded,filled", fontname="DejaVu Sans", fontsize=10];',
       '  edge [color="#666666"];']
for n, t in T.items():
    shape = "diamond" if t["type"] == "Gate" else "box"
    pen = "2.5" if n in crit else "0.8"
    kind = t["title"].split(":")[0] if t["type"] == "Gate" else t["type"]
    label = f"{n}\\n{kind}" + ("\\n(Done)" if t["status"] == "Done" else "")
    dot.append(f'  "{n}" [label="{label}", shape={shape}, fillcolor="{COL[t["type"]]}55", penwidth={pen}];')
for n, t in T.items():
    for d in t["depends_on"].split():
        crit_edge = n in crit and d in crit
        dot.append(f'  "{d}" -> "{n}"' + (' [color="#cc0000", penwidth=2]' if crit_edge else "") + ";")
dot.append("}")
(OUT / "dependencies.dot").write_text("\n".join(dot) + "\n", encoding="utf-8")
subprocess.run(["dot", "-Tpng", "-Gdpi=110", str(OUT / "dependencies.dot"), "-o", str(OUT / "dependencies.png")], check=True)

print(f"Старт {START}, завершення {wd(end)} ({end:.2f} роб. дн.)")
print("Критичний шлях:", " → ".join(n for n in order if n in crit))
for n in order:
    print(f"{n:<8}{wd(ES[n]):%d.%m} – {wd(EF[n]):%d.%m}")
