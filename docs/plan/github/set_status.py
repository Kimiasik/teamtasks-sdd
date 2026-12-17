#!/usr/bin/env python3
"""Розставляє статуси тікетів на дошці GitHub Projects за docs/plan/tickets.csv.

Спершу в налаштуваннях дошки поле Status має містити варіанти:
Backlog, Ready, In Progress, In Review, Blocked, Done.

  python3 docs/plan/github/set_status.py --owner Kimiasik --project 1

Правило: status=Done у tickets.csv → Done; тікети, усі залежності яких Done → Ready;
решта → Backlog. Відповідність ID → номер issue береться з issue-map.csv.
"""
import argparse, csv, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Помилка: gh {' '.join(args)}\n{r.stderr}")
    return r.stdout

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", required=True); ap.add_argument("--project", required=True)
    a = ap.parse_args()

    tickets = {t["id"]: t for t in csv.DictReader((ROOT / "docs/plan/tickets.csv").open(encoding="utf-8"), delimiter=";")}
    imap = {r["ticket"]: int(r["issue"].lstrip("#"))
            for r in csv.DictReader((ROOT / "docs/plan/github/issue-map.csv").open(encoding="utf-8"), delimiter=";")}
    target = {}
    for tid, t in tickets.items():
        if t["status"] == "Done":
            target[tid] = "Done"
        elif all(tickets[d]["status"] == "Done" for d in t["depends_on"].split()):
            target[tid] = "Ready"
        else:
            target[tid] = "Backlog"

    project_id = json.loads(gh("project", "view", a.project, "--owner", a.owner, "--format", "json"))["id"]
    fields = json.loads(gh("project", "field-list", a.project, "--owner", a.owner, "--format", "json"))["fields"]
    status = next(f for f in fields if f["name"] == "Status")
    options = {o["name"]: o["id"] for o in status.get("options", [])}
    missing = {"Backlog", "Ready", "Done"} - set(options)
    if missing:
        sys.exit(f"У полі Status немає варіантів: {', '.join(sorted(missing))}. "
                 f"Наявні: {', '.join(options)}. Додайте їх у Settings дошки й запустіть знову.")

    items = json.loads(gh("project", "item-list", a.project, "--owner", a.owner, "--format", "json", "--limit", "200"))["items"]
    by_num = {i["content"].get("number"): i["id"] for i in items if i.get("content")}
    num2tid = {n: t for t, n in imap.items()}
    for num, item_id in sorted(by_num.items(), key=lambda x: x[0] or 0):
        tid = num2tid.get(num)
        if not tid:
            continue
        gh("project", "item-edit", "--id", item_id, "--field-id", status["id"], "--project-id", project_id,
           "--single-select-option-id", options[target[tid]])
        print(f"#{num:<3} {tid:<8} → {target[tid]}")
    print("Готово.")

if __name__ == "__main__":
    main()
