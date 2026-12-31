"""Screen a batch before catalog generation. Run directly to print the one-minute cards."""
import argparse
import ast
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

CONTROL = Path(__file__).resolve().parents[1] / "control"
sys.path.insert(0, str(CONTROL))
import lean_deps
from common import h, load, require

DIMENSIONS = ("objects", "rule", "control", "information", "resources", "time", "comparison", "endpoint")
ORACLE = re.compile(
    r"胜率|错误率|错判率|误判率|正确率|预测准确率|信号命中率|外生预言机|"
    r"\b(?:win|hit|error|success|misclassification)[ _-]?rate\b|\bpredict(?:ion|ive) accuracy\b", re.I)
IDENTIFIER = r"[A-Za-z_][\w']*(?:\.[A-Za-z_][\w']*)*"


def prose(record, *keys):
    for k in keys:
        s = record.get(k)
        require(isinstance(s, str) and len(s.strip()) >= 4 and
                not re.match(r"(?i)^(?:TODO|TBD|unknown|待填|待补|未填写|占位|<)", s.strip()),
                "FORMATION_TEXT_" + k)


def triage(card, edition, model):
    """A disclaimer, an impressive score or extra witnesses cannot override these vetoes."""
    kind = card["kind"]
    if kind == "EMPIRICAL":
        return "EMPIRICAL"
    if kind == "TOY":
        return "DROP"
    require(kind == "STRUCTURAL", "FORMATION_KIND")
    rule = card["mechanism"]
    premise_text = " ".join([edition["question"], card["intent"]["operational"],
                             *edition["domain"]["external"], *edition["domain"]["scope_conditions"]])
    # Also catch the Boolean oracle prototype even if its author renamed the rule.
    p1 = re.search(r"\.filter\s*\(fun\b[^)]*!=\s*decide\s*\(\s*0\s*<", model)
    if (rule.get("external_oracle") is not False or rule.get("generic_after_replacement") is not False
            or rule.get("source") not in {"PAYOFF", "CONSTRAINT"} or ORACLE.search(premise_text) or p1):
        return "MERGE"
    if rule.get("assumes_result") is not False:
        return "DROP"
    return "STRUCTURAL"


def target(ed):
    return ed["domain"]["name"] + "." + ed["target"]


def check_dependency(text, rule, cfg, domain):
    """A cheap check for disconnected declarations. Elaboration remains a separate step."""
    matches = list(re.finditer(
        rf"(?m)^\s*(?:(?:private|protected|noncomputable)\s+)*"
        rf"(?:def|abbrev|structure|inductive|theorem|lemma)\s+({IDENTIFIER})", text))
    local = lambda name: name.split(".")[-1]
    chunks = {}
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(text)
        chunks[match[1]] = text[match.end():end]
    for name in (cfg["target"], cfg["premise"], rule["lean"]):
        require(re.fullmatch(IDENTIFIER, name) and (name in chunks or
                (name.startswith(domain["name"] + ".") and local(name) in chunks)),
                "FORMATION_DECLARATION")
    edges = {local(k): {local(n) for n in re.findall(IDENTIFIER, body)} for k, body in chunks.items()}
    stack, seen = [local(cfg["target"])], set()
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(edges.get(node, set()) - seen)
    require(local(rule["lean"]) in seen, "FORMATION_DISCONNECTED_RULE")


def check_edge(card, ed, editions, obligations, plan):
    edge = card["edge"]
    parent = ed.get("parent")
    require(edge.get("parent") == parent, "FORMATION_PARENT")
    if plan:
        require(plan["claim"] == ed["id"] and plan["target"] ==
                ("Task.prove" if ed["goal"] == "PROVE" else "Task.refute"), "FORMATION_PLAN")
    if not parent:
        require(edge["kind"] == "ROOT", "FORMATION_ROOT")
        return
    require(ed.get("relation") == edge["kind"], "FORMATION_RELATION")
    seen = {ed["id"]}
    cur = parent
    while cur:
        require(cur in editions and cur not in seen, "FORMATION_PARENT_CYCLE_OR_MISSING")
        seen.add(cur)
        cur = editions[cur].get("parent")
    p, child = target(editions[parent]), target(ed)
    require(p != child, "FORMATION_ALIAS")
    # A failed route carries no implication. Logical claims need a real admission obligation.
    if edge["kind"] == "ROUTE_ONLY":
        require("bridge" not in edge, "FORMATION_ROUTE_ONLY")
        prose(edge, "limit")
        return
    forms = {"NECESSARY": f"{p} → {child}", "SUFFICIENT": f"{child} → {p}",
             "EQUIVALENT": f"{p} ↔ {child}"}
    require(edge["kind"] in forms and obligations["admit"].get(edge.get("bridge")) ==
            forms[edge["kind"]], "FORMATION_BRIDGE")


def check_alignment(card, ed, model, obligations, env):
    intent, dimensions = card["intent"], card["dimensions"]
    prose(intent, "original", "operational", "formal")
    require(len(set(intent[k] for k in ("original", "operational", "formal"))) == 3
            and intent["formal"] == ed["question"], "FORMATION_INTENT")
    prose(dimensions, *DIMENSIONS)
    require(type(card["round"]) is int and card["round"] > 0, "FORMATION_ROUND")
    prose(card, "scope", "changes", "impact", "author")
    domain, goal = ed["domain"], ed["goal"]
    require(goal in ("PROVE", "REFUTE"), "FORMATION_GOAL")
    g, other = ("Task.prove", "Task.refute") if goal == "PROVE" else ("Task.refute", "Task.prove")
    expected = target(ed) if goal == "PROVE" else "¬ " + target(ed)
    require(obligations["final"].get(g) == expected and other not in obligations["final"]
            and not {g, other}.intersection(obligations["admit"]), "FORMATION_TARGET")
    rule = card["mechanism"]
    prose(rule, "mapping", "action_source")
    require(rule["anchor"] in domain["anchors"], "FORMATION_SOURCE")
    contract, blind = card["contract"], card["blind"]
    actions = contract["legal_actions"]
    require(isinstance(actions, list) and len(actions) >= 2 and all(
        isinstance(s, str) and s.strip() for s in actions) and len(set(actions)) == len(actions)
            and sorted(actions) == sorted(domain.get("legal_actions", [])),
        "FORMATION_LEGAL_ACTIONS")
    require(contract["endpoint"] == domain["endpoint"] and contract["quantifiers"] == domain["quantifiers"]
            and contract["units"] == domain["units"], "FORMATION_SCOPE_DRIFT")
    polarity = contract["polarity"]
    require(polarity in ("DIRECT", "NEGATED") and
            contract["answer"] == ("YES" if (goal == "PROVE") == (polarity == "DIRECT") else "NO"),
            "FORMATION_POLARITY")
    require(blind["target"] == target(ed) and blind["unresolved"] == []
            and all(blind[k] == contract[k] for k in ("polarity", "endpoint", "quantifiers", "units"))
            and sorted(blind["actions"]) == sorted(actions), "FORMATION_BLIND_DRIFT")
    prose(blind, "translation", "differences", "reader")
    audit = card["definitions"]
    prose(audit, "reader", "lookup", "custom_reason", "premises_review", "edge_case")
    require(card["author"] != blind["reader"] and card["author"] != audit["reader"],
            "FORMATION_INDEPENDENT_CONTEXT")
    require(audit["conclusion_assumed"] is False, "FORMATION_ASSUMED_RESULT")
    require("Mathlib" in audit["lookup"] and audit["reuse"] in ("CORE", "MATHLIB", "BATTERIES")
            and (audit["reuse"] == "CORE" or any(
                m.startswith(audit["reuse"].title() + ".") for m in env["imports"])),
            "FORMATION_LIBRARY")
    cfg = card["probes"]
    require(cfg["target"] == target(ed) and cfg.get("goal", "PROVE") == goal
            and rule["lean"] in cfg.get("inspect", [])
            and cfg["premise"] == ed.get("entry", domain["name"] + ".admissible")
            and cfg["premise"] != cfg["target"], "FORMATION_PROBE_TARGET")
    check_dependency(model, rule, cfg, domain)
    finite = cfg["finite"]
    require(rule["lean"] not in (cfg["target"], cfg["premise"]) and
            finite["drop"] == rule["relation"] and finite["replace"] == rule["output"] and
            finite["replace"] in finite["domains"], "FORMATION_REPLACEMENT")
    relation = finite["assumptions"][finite["drop"]]
    require(ast.dump(ast.parse(relation, mode="eval")) != ast.dump(ast.parse(finite["claim"], mode="eval")),
            "FORMATION_CIRCULAR_PROBE")
    score = card["score"]
    require(isinstance(score, list) and len(score) == 5 and
            all(type(n) is int and 0 <= n <= 2 for n in score), "FORMATION_SCORE")


def screen(control, cards, editions, *, require_lean=False, show_lean=False):
    if not cards:
        return []
    if __package__:
        from . import probes
    else:
        import probes
    sources = {s["id"]: s for s in load(control / "sources.json")}
    obligations = load(control / "obligations.json")
    rows, roots, intentions = [], {}, {}
    for key, card in sorted(cards.items()):
        require(key in editions and key == card["id"] == editions[key]["id"], "FORMATION_ORPHAN")
        ed = editions[key]
        family = ed.get("family", key.split("-")[0])
        model = (control / "models" / (ed.get("model", family) + ".lean")).read_text()
        plain = probes._strip(model)
        row = {"id": key, "status": triage(card, ed, plain)}
        rows.append(row)
        if row["status"] != "STRUCTURAL":
            continue
        env = lean_deps.environment(ed.get("lean_profile"), ed.get("lean_imports"))
        lean_deps.model_imports(model, env)
        ob = obligations[key]
        plan_path = control / "plans" / (key + ".json")
        plan = load(plan_path) if plan_path.is_file() else None
        check_edge(card, ed, editions, ob, plan)
        check_alignment(card, ed, plain, ob, env)
        ancestor = ed
        while ancestor.get("parent"):
            ancestor = editions[ancestor["parent"]]
        root = ancestor.get("root", "ROOT-" + ancestor.get("family", ancestor["id"].split("-")[0]))
        original = " ".join(card["intent"]["original"].split())
        require(roots.setdefault(root, original) == original and
                intentions.setdefault(original, root) == root, "FORMATION_IDEA_DRIFT")
        result = probes.run(model, card["probes"], env=env, require_lean=require_lean,
                            statements=[*ob["admit"].values(), *ob["final"].values()])
        if show_lean and "lean" in result:
            print(key, result["lean"]["output"])
        row.update(probe=result["status"], warnings=result.get("warnings", []))
        if result["status"] != "pass" and (require_lean or result["status"] != "static-only"):
            row["status"] = "MERGE" if result["status"] == "no-sensitivity" else "REDESIGN"
            row["reason"] = result.get("reason", result.get("error", result["status"]))
            continue
        evidence = result["finite"]
        require(evidence["witness"] != evidence["contrast"] and
                {k for k, v in evidence["original"].items() if v != evidence["sensitivity"][k]}
                == {card["mechanism"]["output"]}, "FORMATION_EVIDENCE")
        score = card["score"]
        digest = h([ed, model, ob, plan, env, [sources[a] for a in ed["domain"]["anchors"]],
                    {k: v for k, v in card.items() if k != "accepted_digest"}])
        row.update(score=score, root=root, round=card["round"], digest=digest,
                   evidence={k: evidence[k] for k in ("witness", "contrast", "original", "sensitivity")},
                   status="RANK" if min(score[:3]) > 0 and sum(score) >= 8 else "MERGE")
    rank(rows)
    bind_rounds(rows, cards)
    return rows


def rank(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["status"] == "RANK":
            groups[r["root"], r["round"]].append(r)
    for batch in groups.values():
        batch.sort(key=lambda r: (-sum(r["score"]), *(-r["score"][i] for i in (0, 2, 1)), r["id"]))
        for i, row in enumerate(batch, 1):
            row.update(rank=i, status="REVIEW" if i <= 2 else "MERGE")


def bind_rounds(rows, cards):
    """Bind approvals to ranking order. Renumbering a losing draft requires a closed prior round."""
    batches = defaultdict(list)
    for row in rows:
        if row["status"] == "REVIEW":
            batches[row["root"], row["round"]].append(row)
    closed = {}
    for (root, number), group in sorted(batches.items()):
        prefix = []
        previous = closed.get((root, number - 1))
        require(number == 1 or previous, "FORMATION_NO_PREVIOUS_ROUND")
        for row in sorted(group, key=lambda r: r["rank"]):
            card = cards[row["id"]]
            require(card.get("previous_round") == previous, "FORMATION_ROUND_CHANGED")
            prefix.append(row["digest"])
            row["digest"] = h([root, number, prefix])
        if all(cards[r["id"]].get("accepted_digest") == r["digest"] for r in group):
            closed[root, number] = h(sorted(r["digest"] for r in group))
            for row in group:
                row["round_digest"] = closed[root, number]


def minute_card(row, card):
    require(row["status"] == "REVIEW", "FORMATION_QUOTA")
    point = lambda k: json.dumps(row["evidence"][k], ensure_ascii=False, sort_keys=True)
    return "\n".join([
        f'## {row["id"]} · {row["root"]} 第 {row["round"]} 轮第 {row["rank"]} 名',
        "原意　" + card["intent"]["original"],
        "目标　" + card["intent"]["formal"] + "　求解成功时原问答案 " + card["contract"]["answer"],
        "盲译　" + card["blind"]["translation"],
        "差异　" + card["blind"]["differences"] + "　" + card["changes"],
        "范围　" + card["scope"],
        "见证　" + point("witness") + " / " + point("contrast"),
        "替换　" + point("original") + " → " + point("sensitivity"),
        "价值　" + card["impact"],
        f'预筛　{row["probe"]}　静态提示 {len(row["warnings"])} 项',
        "确认后复制至 accepted_digest　" + row["digest"]])


def read_cards(control):
    return {p.name.removesuffix(".formation.json"): load(p)
            for p in (control.parent / "ops/research/cards").glob("*.formation.json")}


def validate_catalog(control, editions, grandfathered):
    by_id = {e["id"]: e for e in editions}
    cards = read_cards(control)
    require(set(by_id) - set(grandfathered) == set(cards), "FORMATION_CARD_SET")
    values = {r["claim"]: r["grade"] for r in load(control / "value.json")}
    for r in screen(control, cards, by_id, require_lean=True):
        key = r["id"]
        require(values.get(key) == "KEEP" and r["status"] == "REVIEW",
                f'FORMATION_BLOCKED {key} {r["status"]} {r.get("reason", "")}')
        require(cards[key].get("accepted_digest") == r["digest"], "FORMATION_REVIEW " + key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-lean", action="store_true")
    parser.add_argument("--show-lean", action="store_true", help="display the Lean diagnostics from this run")
    args = parser.parse_args()
    cards = read_cards(CONTROL)
    editions = {p.stem: load(p) for p in (CONTROL / "editions").glob("*.json")}
    ci = os.environ.get("CI", "").lower() in ("1", "true")
    rows = screen(CONTROL, cards, editions, require_lean=args.require_lean or ci, show_lean=args.show_lean)
    if not rows:
        print("没有新增题卡，未执行预筛构建。")
    for row in rows:
        if row["status"] == "REVIEW":
            card = cards[row["id"]]
            if card.get("accepted_digest") != row["digest"]:
                print(minute_card(row, card))
            else:
                print(row["id"], "已记录审阅版本", row["probe"])
            if "round_digest" in row and row["rank"] == 1:
                print(row["root"], "下一轮 previous_round", row["round_digest"])
        else:
            print(row["id"], row["status"], row.get("reason", ""))
        for warning in row.get("warnings", []):
            print(json.dumps(warning, ensure_ascii=False))
    raise SystemExit(int(any(r.get("probe") == "error" for r in rows)))
