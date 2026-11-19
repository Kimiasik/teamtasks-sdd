#!/usr/bin/env python3
"""Створює тікети плану в GitHub Issues з docs/plan/tickets.csv.

Потрібен GitHub CLI (`brew install gh`, далі `gh auth login`;
для дошки Projects ще `gh auth refresh -s project`).

  python3 docs/plan/github/import_issues.py --dry-run
  python3 docs/plan/github/import_issues.py --repo OWNER/REPO [--project N]

Що робить:
  1. мітки type:* і віхи «Етап 0…4»;
  2. issue на кожен тікет, у заголовку — ID тікета ([T-04] …), у тілі — джерело в SRS,
     критерії прийняття, сценарії, виконавець, оцінка, Definition of Done;
  3. другим проходом додає «Blocked by #N» і пробує встановити вбудовану
     залежність GitHub (issue dependencies API; якщо вона недоступна — лишається текст);
  4. закриває тікети зі статусом Done (T-01, ADD-001, G-00);
  5. за --project N додає всі issues на дошку GitHub Projects;
  6. записує відповідність ID → номер issue в docs/plan/github/issue-map.csv.
Повторний запуск пропускає вже створені issues (за префіксом [ID] у заголовку).
"""
import argparse, csv, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TYPES = {"Specification": "8c8c8c", "Addendum": "b07aa1", "Test": "4e79a7", "Feature": "59a14f",
         "Verification": "edc948", "Validation": "f28e2b", "Documentation": "76b7b2", "Gate": "e15759"}
STAGES = {"0": "Етап 0 — специфікація і план", "1": "Етап 1 — фундамент, автентифікація, користувачі",
          "2": "Етап 2 — проєкти, завдання, статуси", "3": "Етап 3 — дошка, коментарі, НФВ-тести",
          "4": "Етап 4 — документація, верифікація, валідація"}
DOD = {
    "Specification": "Документ затверджено на SPEC-GATE і зафіксовано тегом.",
    "Addendum": "Зміну внесено в SRS (нова версія, реєстр адендумів), check_spec.py — OK, SPEC-GATE — GO.",
    "Test": "Кожен SC-ID із джерела має автоматизований тест із тим самим ID у назві; тести запускаються і падають до реалізації (red); затверджено на TEST-GATE.",
    "Feature": "Усі тести відповідних SC проходять; diff переглянуто людиною; немає функціональності поза REQ-ID; затверджені тести не змінено.",
    "Verification": "Звіт прогону тестів і перевірок (покриття, check_spec, НФВ) додано в коментар; висновок людини: прийнято / повернуто.",
    "Validation": "Людина пройшла ключові потоки вручну й підтвердила, що система розв'язує задум (spec/idea.md); результат записано в logs/.",
    "Documentation": "Документ у репозиторії, відповідає SRS; переглянуто людиною.",
    "Gate": "Рішення GO / REVISE / NO-GO з обґрунтуванням записано в logs/; Gate не створює код і тести.",
}

def sh(args, input=None, check=True):
    r = subprocess.run(args, input=input, text=True, capture_output=True)
    if check and r.returncode != 0:
        sys.exit(f"Помилка: {' '.join(args)}\n{r.stderr}")
    return r

def scenarios_for(reqs_field, trace):
    ids = set(re.findall(r"REQ-(?:F|IF|NF)-\d{3}", reqs_field))
    for m in re.finditer(r"(REQ-(?:F|IF|NF))-(\d{3})\.\.(\d{3})", reqs_field):
        ids |= {r for r in trace if r.startswith(m.group(1) + "-") and int(m.group(2)) <= int(r[-3:]) <= int(m.group(3))}
    sc = sorted({s for r in ids for s in re.findall(r"SC-[A-Z]+-\d+", trace[r]["bdd_scenarios"])})
    return sorted(ids), sc

def body(t, trace, blocked=""):
    ids, sc = scenarios_for(t["reqs"], trace)
    ac = ", ".join("AC-" + r[4:] for r in ids) or "—"
    return "\n".join([
        f"**ID тікета:** {t['id']}  ·  **Тип:** {t['type']}  ·  **Етап:** {t['stage']}",
        f"**Джерело в SRS (`spec-v1.1`):** {t['reqs']}",
        f"**Критерії прийняття:** {ac} — див. `spec/srs.tex`",
        f"**BDD-сценарії:** {', '.join(sc) or '—'} — див. `spec/features/`",
        f"**Виконує:** {t['executor']}  ·  **Приймає:** Людина (студент)",
        f"**Оцінка:** агент {t['agent_days']} дн, людина {t['human_hours']} год",
        f"**Blocked by:** {blocked or t['depends_on'] or '—'}",
        "", "### Definition of Done", DOD[t["type"]], "",
        "_Створено з `docs/plan/tickets.csv` (план затверджено на PLAN-GATE). Нова функціональність у цьому тікеті не додається: прогалина в SRS → статус Blocked і тікет Addendum._",
    ])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo"); ap.add_argument("--project", type=int); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    tickets = list(csv.DictReader((ROOT / "docs/plan/tickets.csv").open(encoding="utf-8"), delimiter=";"))
    trace = {r["req_id"]: r for r in csv.DictReader((ROOT / "spec/traceability.csv").open(encoding="utf-8"), delimiter=";")}
    if a.dry_run:
        for t in tickets:
            print(f"--- [{t['id']}] {t['title']}  (type:{t['type'].lower()}, {STAGES[t['stage']]})")
            print(body(t, trace) + "\n")
        return
    if not a.repo: sys.exit("Вкажіть --repo OWNER/REPO")
    R = ["--repo", a.repo]

    for name, color in TYPES.items():
        sh(["gh", "label", "create", f"type:{name.lower()}", "--color", color, "--force", *R])
    sh(["gh", "label", "create", "blocked", "--color", "000000", "--force",
        "--description", "Потрібен адендум або рішення людини", *R])
    existing_ms = {m["title"] for m in json.loads(sh(["gh", "api", f"repos/{a.repo}/milestones?state=all"]).stdout)}
    for title in STAGES.values():
        if title not in existing_ms:
            sh(["gh", "api", f"repos/{a.repo}/milestones", "-f", f"title={title}"])

    have = {re.match(r"\[([^\]]+)\]", i["title"]).group(1): i["number"]
            for i in json.loads(sh(["gh", "issue", "list", *R, "--state", "all", "--limit", "300",
                                    "--json", "number,title"]).stdout) if i["title"].startswith("[")}
    num = dict(have)
    for t in tickets:
        if t["id"] in num:
            print(f"пропущено {t['id']} (#{num[t['id']]})"); continue
        url = sh(["gh", "issue", "create", *R, "--title", f"[{t['id']}] {t['title']}",
                  "--label", f"type:{t['type'].lower()}", "--milestone", STAGES[t["stage"]],
                  "--body-file", "-"], input=body(t, trace)).stdout.strip()
        num[t["id"]] = int(url.rstrip("/").split("/")[-1]); print(f"створено {t['id']} → #{num[t['id']]}")

    warned = False
    for t in tickets:
        deps = t["depends_on"].split()
        if not deps: continue
        blocked = ", ".join(f"#{num[d]} ({d})" for d in deps)
        sh(["gh", "issue", "edit", str(num[t["id"]]), *R, "--body-file", "-"], input=body(t, trace, blocked))
        for d in deps:
            dep_id = sh(["gh", "api", f"repos/{a.repo}/issues/{num[d]}", "--jq", ".id"]).stdout.strip()
            r = sh(["gh", "api", "-X", "POST", f"repos/{a.repo}/issues/{num[t['id']]}/dependencies/blocked_by",
                    "-F", f"issue_id={dep_id}"], check=False)
            if r.returncode != 0 and "already" not in r.stderr.lower() and not warned:
                print("Увага: вбудовані залежності GitHub недоступні — залишено текст «Blocked by» в описі."); warned = True

    for t in tickets:
        if t["status"] == "Done":
            sh(["gh", "issue", "close", str(num[t["id"]]), *R, "--comment",
                "Виконано до старту реалізації (див. logs/ і тег spec-v1.1)."], check=False)

    if a.project:
        owner = a.repo.split("/")[0]
        for t in tickets:
            sh(["gh", "project", "item-add", str(a.project), "--owner", owner,
                "--url", f"https://github.com/{a.repo}/issues/{num[t['id']]}"], check=False)
        print(f"Додано на дошку Projects #{a.project}. Статуси виставте за docs/plan/plan.md, розділ 1.")

    out = ROOT / "docs/plan/github/issue-map.csv"
    with out.open("w", encoding="utf-8") as f:
        f.write("ticket;issue\n" + "".join(f"{t['id']};#{num[t['id']]}\n" for t in tickets))
    print(f"Готово. Відповідність записано в {out.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
