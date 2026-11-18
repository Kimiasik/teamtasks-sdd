#!/usr/bin/env python3
"""Механічна контрольна перевірка специфікації (крок 14 лаб. роботи №2).

Перевіряє узгодженість spec/srs.tex, spec/features/*.feature і spec/traceability.csv:
  1. множина ID вимог у SRS == множина ID у матриці;
  2. кожна вимога має непорожні формулювання і критерій прийняття;
  3. ID сценаріїв унікальні, кожен сценарій посилається хоча б на одну вимогу;
  4. теги @REQ у сценаріях і колонка bdd_scenarios у матриці збігаються в обидва боки;
  5. у сценаріях використовуються лише терміни статусів/пріоритетів із глосарію;
  6. у формулюваннях вимог немає розмитих слів.
Запуск: python3 spec/tools/check_spec.py   (код виходу 0 — проблем немає)
"""
import csv, re, sys
from pathlib import Path

SPEC = Path(__file__).resolve().parent.parent
problems = []

def parse_req_macros(tex):
    """Повертає {id: [title, statement, ac, scenarios]} для кожного \\req{..}{..}{..}{..}{..}."""
    out, i = {}, 0
    while (i := tex.find("\\req{", i)) != -1:
        if tex[i - 1:i] == "\\" or tex.startswith("\\req{\\", i):
            i += 1; continue
        j, args = i + 4, []
        while len(args) < 5 and j < len(tex) and tex[j] == "{":
            depth, k = 0, j
            while True:
                c = tex[k]
                if c == "\\": k += 2; continue
                if c == "{": depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0: break
                k += 1
            args.append(tex[j + 1:k]); j = k + 1
            while j < len(tex) and tex[j] in " \n": j += 1
        if len(args) == 5 and args[0].startswith("REQ-"):
            out[args[0]] = args[1:]
        i = j
    return out

tex = (SPEC / "srs.tex").read_text(encoding="utf-8")
reqs = parse_req_macros(tex)

# 2. непорожні поля
for rid, (title, stmt, ac, sc) in reqs.items():
    if len(stmt.strip()) < 20: problems.append(f"{rid}: порожнє/коротке формулювання")
    if len(ac.strip()) < 20: problems.append(f"{rid}: відсутній критерій прийняття")

# 1. матриця
rows = list(csv.DictReader((SPEC / "traceability.csv").open(encoding="utf-8"), delimiter=";"))
csv_ids = [r["req_id"] for r in rows]
if len(csv_ids) != len(set(csv_ids)): problems.append("дублікати ID у traceability.csv")
for x in sorted(set(reqs) - set(csv_ids)): problems.append(f"{x}: є в SRS, немає в матриці")
for x in sorted(set(csv_ids) - set(reqs)): problems.append(f"{x}: є в матриці, немає в SRS")
for r in rows:
    if r["acceptance_criterion"] != "AC-" + r["req_id"][4:]:
        problems.append(f"{r['req_id']}: невідповідний ID критерію {r['acceptance_criterion']}")

# 3. сценарії
scen = {}  # SC-id -> set(REQ)
for f in sorted((SPEC / "features").glob("*.feature")):
    lines = f.read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(lines):
        s = line.strip()
        if s.startswith("@"):
            tags = s.split()
            scs = [t[1:] for t in tags if t.startswith("@SC-")]
            rq = {t[1:] for t in tags if t.startswith("@REQ-")}
            nxt = lines[n + 1].strip() if n + 1 < len(lines) else ""
            if not nxt.startswith("Scenario"):
                problems.append(f"{f.name}:{n+1}: теги не перед сценарієм"); continue
            if len(scs) != 1: problems.append(f"{f.name}:{n+1}: сценарій має мати рівно один @SC-тег")
            if not rq: problems.append(f"{f.name}:{n+1}: сценарій без @REQ-тегу")
            for sc in scs:
                if sc in scen: problems.append(f"{sc}: дублікат ID сценарію")
                scen[sc] = rq
            for x in rq - set(reqs): problems.append(f"{scs}: посилання на неіснуючу вимогу {x}")
        elif s.startswith("Scenario") and not lines[n - 1].strip().startswith("@"):
            problems.append(f"{f.name}:{n+1}: сценарій без тегів")
        for m in re.finditer(r'статус(?:ом)? "([^"]+)"', s):
            if m.group(1) not in {"нове", "в роботі", "виконано", "<from>", "<to>"}:
                if "кодом" not in s:
                    problems.append(f"{f.name}:{n+1}: статус «{m.group(1)}» не з глосарію")
        for m in re.finditer(r'пріоритет "([^"]+)"', s):
            if m.group(1) not in {"високий", "середній", "низький"}:
                problems.append(f"{f.name}:{n+1}: пріоритет «{m.group(1)}» не з глосарію")

# 4. двобічна відповідність тегів і матриці
for r in rows:
    listed = set(re.findall(r"SC-[A-Z]+-\d+", r["bdd_scenarios"]))
    for sc in listed:
        if sc not in scen: problems.append(f"{r['req_id']}: сценарій {sc} не існує")
        elif r["req_id"] not in scen[sc]:
            problems.append(f"{r['req_id']}: у матриці вказано {sc}, але сценарій не має тегу @{r['req_id']}")
for sc, rq in scen.items():
    for x in rq:
        row = next((r for r in rows if r["req_id"] == x), None)
        if row and sc not in row["bdd_scenarios"] and "усі SC" not in row["bdd_scenarios"]:
            problems.append(f"{sc}: тег @{x} є, але в матриці для {x} сценарій не вказано")
for r in rows:
    if r["req_id"] in reqs:
        in_tex = set(re.findall(r"SC-[A-Z]+-\d+", reqs[r["req_id"]][3]))
        in_csv = set(re.findall(r"SC-[A-Z]+-\d+", r["bdd_scenarios"]))
        if in_tex != in_csv:
            problems.append(f"{r['req_id']}: сценарії в SRS {sorted(in_tex)} ≠ у матриці {sorted(in_csv)}")

# 6. розмиті формулювання
VAGUE = ["швидко", "зручн", "інтуїтив", "тощо", "і т.д", "за потреби", "якщо можливо",
         "оптимальн", "достатньо", "приблизно", "зазвичай", "user-friendly", "гнучк", "ефективн"]
for rid, (title, stmt, ac, sc) in reqs.items():
    for w in VAGUE:
        if w in (stmt + " " + ac).lower():
            problems.append(f"{rid}: розмите слово «{w}»")

print(f"Вимог у SRS: {len(reqs)}; рядків матриці: {len(rows)}; сценаріїв: {len(scen)}")
print(f"Вимог без BDD-сценарію (лише критерій прийняття): "
      f"{', '.join(r['req_id'] for r in rows if r['bdd_scenarios'] == '—') or 'немає'}")
if problems:
    print(f"\nЗНАЙДЕНО ПРОБЛЕМ: {len(problems)}")
    for p in problems: print(" -", p)
    sys.exit(1)
print("\nOK: суперечностей між SRS, сценаріями та матрицею не виявлено.")
