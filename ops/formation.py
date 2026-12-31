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
if __package__:
    from . import approval, probes
else:
    import approval, probes

DIMENSIONS = ("objects", "rule", "control", "information", "resources", "time", "comparison", "endpoint")
PER_ROOT = 2
PER_ROUND = 2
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
    projection = rule.get("slice")
    require(isinstance(projection, dict) and set(projection) == {"rule", "claim", "inputs"},
            "FORMATION_SLICE")
    for name in (cfg["target"], cfg["premise"], rule["lean"], projection["rule"], projection["claim"]):
        require(re.fullmatch(IDENTIFIER, name) and (name in chunks or
                (name.startswith(domain["name"] + ".") and local(name) in chunks)),
                "FORMATION_DECLARATION")
    edges = {local(k): {local(n) for n in re.findall(IDENTIFIER, body)} for k, body in chunks.items()}
    def reachable(name):
        stack, seen = [local(name)], set()
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend(edges.get(node, set()) - seen)
        return seen

    target_refs = reachable(cfg["target"])
    require(local(rule["lean"]) in target_refs, "FORMATION_DISCONNECTED_RULE")
    require(local(projection["claim"]) in target_refs and
            local(rule["lean"]) in reachable(projection["rule"]), "FORMATION_DISCONNECTED_SLICE")


def check_impacts(card, ed):
    """One checked impact per external assumption or unmapped scope item."""
    impacts = card.get("assumption_impacts")
    links = ed["assumption_links"]
    expected = {}
    for group, prefix in (("external", "E"), ("scope_conditions", "S")):
        for i, statement in enumerate(ed["domain"][group], 1):
            key = f"{prefix}{i}"
            require(key in links, "FORMATION_ASSUMPTION_BINDING")
            if prefix == "E" or not links[key]["lean"]:
                expected[key] = statement
    require(isinstance(impacts, dict) and set(impacts) == set(expected), "FORMATION_IMPACTS")
    seen = set()
    for key, statement in expected.items():
        item = impacts[key]
        require(isinstance(item, dict) and
                set(item) == {"statement", "affected", "if_false", "check", "evidence_point"}
                and item["statement"] == statement, "FORMATION_IMPACT_STATEMENT " + key)
        fields = ("affected", "if_false", "check")
        prose(item, *fields)
        content = tuple(item[n].strip() for n in fields)
        require(len(set(content) | {statement.strip()}) == 4 and content not in seen,
                "FORMATION_IMPACT_PLACEHOLDER " + key)
        seen.add(content)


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
    prose(card, "scope", "changes", "author")
    approval.impact(card)
    check_impacts(card, ed)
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
    require(set(cards) == set(editions), "FORMATION_CARD_SET")
    if not cards:
        return []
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
                            projection=card["mechanism"]["slice"],
                            statements=[*ob["admit"].values(), *ob["final"].values()])
        if show_lean and "lean" in result:
            print(key, result["lean"]["output"], file=sys.stderr)
        row.update(probe=result["status"], warnings=result.get("warnings", []))
        if result["status"] != "pass":
            row["status"] = "MERGE" if result["status"] == "no-sensitivity" else "REDESIGN"
            row["reason"] = result.get("reason", result.get("error", result["status"]))
            continue
        receipt = result.get("evidence")
        require(receipt and receipt["finite"] == result["finite"] and
                result["lean"]["status"] == "pass", "FORMATION_PROBE_ARTIFACT")
        row["artifact"] = receipt
        if h(card.get("evidence")) != h(receipt):
            row.update(status="REDESIGN", reason="FORMATION_PROBE_ARTIFACT")
            continue
        evidence = receipt["finite"]
        checked = {h(evidence[k]) for k in ("witness", "contrast", "original")}
        for name, item in card["assumption_impacts"].items():
            require(h(item["evidence_point"]) in checked, "FORMATION_IMPACT_POINT " + name)
        require(evidence["witness"] != evidence["contrast"] and
                {k for k, v in evidence["original"].items() if v != evidence["sensitivity"][k]}
                == {card["mechanism"]["output"]}, "FORMATION_EVIDENCE")
        score = card["score"]
        digest = h([ed, model, ob, plan, env, [sources[a] for a in ed["domain"]["anchors"]], card])
        row.update(score=score, root=root, round=card["round"], digest=digest,
                   evidence={k: evidence[k] for k in ("witness", "contrast", "original", "sensitivity")},
                   status="RANK" if min(score[:3]) > 0 and sum(score) >= 8 else "MERGE")
    rank(rows)
    bind_rounds(control, rows, cards)
    return rows


def rank(rows):
    order = lambda r: (-sum(r["score"]), *(-r["score"][i] for i in (0, 2, 1)), r["id"])
    groups = defaultdict(list)
    rounds = defaultdict(list)
    for r in rows:
        if r["status"] == "RANK":
            groups[r["root"], r["round"]].append(r)
    for batch in groups.values():
        for i, row in enumerate(sorted(batch, key=order), 1):
            row.update(rank=i, status="MERGE")
            if i <= PER_ROOT:
                rounds[row["round"]].append(row)
    for batch in rounds.values():
        for i, row in enumerate(sorted(batch, key=order), 1):
            row.update(global_rank=i, status="REVIEW" if i <= PER_ROUND else "MERGE")


def bind_rounds(control, rows, cards):
    """Rounds are shared by all roots. Only verified human signatures close a round."""
    batches = defaultdict(list)
    for row in rows:
        if row["status"] == "REVIEW":
            batches[row["round"]].append(row)
    previous = None
    for sequence, (number, group) in enumerate(sorted(batches.items()), 1):
        prefix = []
        require(number == sequence and (number == 1 or previous), "FORMATION_NO_PREVIOUS_ROUND")
        for row in sorted(group, key=lambda r: r["global_rank"]):
            card = cards[row["id"]]
            require(card.get("previous_round") == previous, "FORMATION_ROUND_CHANGED")
            prefix.append([row["id"], row["root"], row["rank"], row["digest"]])
            row["digest"] = h([number, previous, prefix])
            if (control.parent / "ops/research/approvals" / (row["id"] + ".json")).is_file():
                row["approval"] = approval.verify(control, card, row)
        previous = None
        if all(r.get("approval") for r in group):
            previous = h(sorted(r["digest"] for r in group))
            for row in group:
                row["round_digest"] = previous


def minute_card(row, card):
    require(row["status"] == "REVIEW", "FORMATION_QUOTA")
    point = lambda k: json.dumps(row["evidence"][k], ensure_ascii=False, sort_keys=True)
    return "\n".join([
        f'## {row["id"]} · 第 {row["round"]} 轮全局第 {row["global_rank"]} 名 · '
        f'{row["root"]} 第 {row["rank"]} 名',
        "原意　" + card["intent"]["original"],
        "目标　" + card["intent"]["formal"] + "　求解成功时原问答案 " + card["contract"]["answer"],
        "盲译　" + card["blind"]["translation"],
        "差异　" + card["blind"]["differences"] + "　" + card["changes"],
        "范围　" + card["scope"],
        "见证　" + point("witness") + " / " + point("contrast"),
        "替换　" + point("original") + " → " + point("sensitivity"),
        "系统　" + card["impact"]["system"],
        "判断　" + card["impact"]["decision"],
        "改变　" + card["impact"]["change"],
        *(f'{k}　{item["statement"]}　{item["affected"]}　{item["if_false"]}　{item["check"]}　'
          f'{json.dumps(item["evidence_point"], sort_keys=True)}'
          for k, item in card["assumption_impacts"].items()),
        f'预筛　{row["probe"]}　静态提示 {len(row["warnings"])} 项',
        "待签收版本　" + row["digest"]])


def read_cards(control):
    return {p.name.removesuffix(".formation.json"): load(p)
            for p in (control.parent / "ops/research/cards").glob("*.formation.json")}


def validate_catalog(control, editions):
    by_id = {e["id"]: e for e in editions}
    cards = read_cards(control)
    require(set(by_id) == set(cards), "FORMATION_CARD_SET")
    approvals = {}
    receipts = control.parent / "ops/research/approvals"
    require({p.stem for p in receipts.glob("*.json")} <= set(by_id), "FORMATION_ORPHAN_APPROVAL")
    values = {r["claim"]: r["grade"] for r in load(control / "value.json")}
    for r in screen(control, cards, by_id, require_lean=True):
        key = r["id"]
        require(values.get(key) == "KEEP" and r["status"] == "REVIEW",
                f'FORMATION_BLOCKED {key} {r["status"]} {r.get("reason", "")}')
        require(r.get("approval"), "FORMATION_REVIEW " + key)
        approvals[key] = r["approval"]
    return approvals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-lean", action="store_true")
    parser.add_argument("--show-lean", action="store_true", help="display the Lean diagnostics from this run")
    parser.add_argument("--emit-evidence", action="store_true",
                        help="emit replayable probe artifacts keyed by candidate ID")
    args = parser.parse_args()
    cards = read_cards(CONTROL)
    editions = {p.stem: load(p) for p in (CONTROL / "editions").glob("*.json")}
    ci = os.environ.get("CI", "").lower() in ("1", "true")
    rows = screen(CONTROL, cards, editions, require_lean=args.require_lean or ci or args.emit_evidence,
                  show_lean=args.show_lean)
    if args.emit_evidence:
        result = {r["id"]: r["artifact"] for r in rows if "artifact" in r}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        for row in rows:
            if row["id"] not in result:
                print(row["id"], row["status"], row.get("reason", ""), file=sys.stderr)
        raise SystemExit(int(len(result) != len(cards)))
    if not rows:
        print("没有新增题卡，未执行预筛构建。")
    for row in rows:
        if row["status"] == "REVIEW":
            card = cards[row["id"]]
            if not row.get("approval"):
                print(minute_card(row, card))
            else:
                print(row["id"], "已记录审阅版本", row["probe"])
            if "round_digest" in row and row["global_rank"] == 1:
                print("下一轮 previous_round", row["round_digest"])
        else:
            print(row["id"], row["status"], row.get("reason", ""))
        for warning in row.get("warnings", []):
            print(json.dumps(warning, ensure_ascii=False))
    raise SystemExit(int(any(r.get("probe") == "error" or
                             r.get("reason") == "FORMATION_PROBE_ARTIFACT" for r in rows)))
