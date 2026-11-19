#!/usr/bin/env python3
"""Перевірка й розрахунок плану (лабораторна №3).

  python3 docs/plan/tools/plan_check.py [docs/plan/tickets.csv]

1. Простежуваність: кожен тікет (крім Gate) має джерело в SRS; кожна вимога зі
   spec/traceability.csv має тікет-тест (Test) і тікет-виробник (Feature/Documentation)
   або явно перевіряється тікетом Verification.
2. Граф залежностей: усі залежності існують, циклів немає, Feature не стартує,
   поки перед ним (транзитивно) немає Gate з тестами (TEST-GATE).
3. Метод критичного шляху (CPM) за agent_days + людським часом (human_hours / CAP).
4. Людські години по етапах vs пропускна здатність людини.
"""
import csv, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CAP = 2.0   # годин людини на робочий день (рішення студента на рев'ю плану)

tick_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs/plan/tickets.csv"
T = {r["id"]: r for r in csv.DictReader(tick_path.open(encoding="utf-8"), delimiter=";")}
REQS = [r["req_id"] for r in csv.DictReader((ROOT / "spec/traceability.csv").open(encoding="utf-8"), delimiter=";")]
problems, notes = [], []

def expand(field):
    """REQ-F-010..026 → REQ-F-010, …, REQ-F-026 (лише наявні ID)."""
    out = set()
    for tok in field.split():
        m = re.fullmatch(r"(REQ-(?:F|IF|NF))-(\d{3})\.\.(\d{3})", tok)
        if m:
            p, a, b = m.group(1), int(m.group(2)), int(m.group(3))
            out |= {x for x in REQS if x.startswith(p + "-") and a <= int(x[-3:]) <= b}
        elif tok.startswith("REQ-"):
            if tok.endswith("*") or re.fullmatch(r"REQ-(F|IF|NF)", tok):
                notes.append(f"{tok}: шаблон не рахується як покриття — вкажіть ID явно")
            elif tok not in REQS:
                problems.append(f"посилання на неіснуючу вимогу {tok}")
            else:
                out.add(tok)
    return out

# 1. джерело в SRS
for t in T.values():
    if t["type"] != "Gate" and not re.search(r"REQ-|CON-|усі REQ", t["reqs"]):
        problems.append(f"{t['id']}: немає джерела в специфікації — вилучити або повернути на уточнення")

cov = defaultdict(lambda: defaultdict(list))
for t in T.values():
    for r in expand(t["reqs"]):
        cov[r][t["type"]].append(t["id"])
for r in REQS:
    c = cov[r]
    if not c.get("Test") and not c.get("Verification"):
        problems.append(f"{r}: немає тікета Test/Verification")
    if not (c.get("Feature") or c.get("Documentation")) and not r.startswith(("REQ-NF-001", "REQ-NF-007")):
        problems.append(f"{r}: немає тікета-виробника (Feature/Documentation)")

# 2. граф
for t in T.values():
    for d in t["depends_on"].split():
        if d not in T: problems.append(f"{t['id']}: залежність від неіснуючого {d}")
order, state = [], {}
def visit(n, stack=()):
    if state.get(n) == 2: return
    if state.get(n) == 1: problems.append("цикл: " + " → ".join(stack + (n,))); return
    state[n] = 1
    for d in T[n]["depends_on"].split():
        if d in T: visit(d, stack + (n,))
    state[n] = 2; order.append(n)
for n in T: visit(n)

def ancestors(n, seen=None):
    seen = set() if seen is None else seen
    for d in T[n]["depends_on"].split():
        if d in T and d not in seen:
            seen.add(d); ancestors(d, seen)
    return seen
for t in T.values():
    if t["type"] == "Feature" and not any(T[a]["type"] == "Gate" and "TEST-GATE" in T[a]["title"] for a in ancestors(t["id"])):
        problems.append(f"{t['id']}: Feature не заблокований жодним TEST-GATE")

# 3. CPM: тривалість = max(час агента, час людини / CAP)
dur = {n: max(float(T[n]["agent_days"]), float(T[n]["human_hours"]) / CAP) for n in T}
ES, EF = {}, {}
for n in order:
    ES[n] = max((EF[d] for d in T[n]["depends_on"].split() if d in EF), default=0.0)
    EF[n] = ES[n] + dur[n]
end = max(EF.values())
succ = defaultdict(list)
for n in T:
    for d in T[n]["depends_on"].split(): succ[d].append(n)
LF, LS = {}, {}
for n in reversed(order):
    LF[n] = min((LS[s] for s in succ[n]), default=end)
    LS[n] = LF[n] - dur[n]
crit = [n for n in order if abs(LS[n] - ES[n]) < 1e-9]

print(f"Тікетів: {len(T)}; вимог: {len(REQS)}; тривалість проєкту: {end:.1f} роб. дн.")
print("Критичний шлях: " + " → ".join(crit))
print("\nID     тип            трив  ES    EF    резерв")
for n in order:
    print(f"{n:<6} {T[n]['type']:<14} {dur[n]:<5.2f} {ES[n]:<5.2f} {EF[n]:<5.2f} {LS[n]-ES[n]:.2f}{'  *' if n in crit else ''}")

# 4. людські години
hs = defaultdict(float); ags = defaultdict(float)
for t in T.values():
    hs[t["stage"]] += float(t["human_hours"]); ags[t["stage"]] += float(t["agent_days"])
print("\nЕтап  агент, дн  людина, год  людина, дн при CAP={:.0f} год/дн".format(CAP))
for s in sorted(hs):
    print(f"{s:<5} {ags[s]:<10.1f} {hs[s]:<12.1f} {hs[s]/CAP:.1f}")
gate_h = sum(float(t["human_hours"]) for t in T.values() if t["type"] in ("Gate", "Validation"))
print(f"Усього людських годин: {sum(hs.values()):.1f}, з них Gate/Validation: {gate_h:.1f}")

for n in notes: print("ЗАУВАЖЕННЯ:", n)
if problems:
    print(f"\nПРОБЛЕМИ ({len(problems)}):"); [print(" -", p) for p in problems]; sys.exit(1)
print("\nOK: план узгоджений зі специфікацією.")
