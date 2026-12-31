"""Check a public /api/state?archive=1 snapshot on stdin or in a JSON file.

Only public metadata is checked. This does not fetch GitHub files, replay a
workflow, authenticate an OIDC publication or establish a Lean conclusion.
Use --index control/index.json to require an exact active catalog match.
Exit 0 means a consistent complete public projection, 2 a preview, 1 an error.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

if __package__:
    from .planner import CAT_FIELDS, eligible_claims
else:
    from planner import CAT_FIELDS, eligible_claims

REPO = "https://github.com/lianyu19664/mechanism-research-workbench"
ROLES = {"R_MAP", "R_TRACE", "R_LOGIC", "D_CLOSE", "D_GAIN", "VALUE", "JUDGE"}
GOALS = {"ADMIT": "ADMITTED", "PROVE": "PROVED", "REFUTE": "REFUTED", "REPLAY": "REPLAYED"}
SETS = ("nodes", "links", "runs", "budgets", "queue", "digests", "proofs", "withdrawn",
        "controls", "counterexamples", "withdrawnCases", "replays")
BUILD_HASHES = ("subject_hash", "report_hash", "spec_digest", "kernel_hash", "environment", "log")
HASHES = ("subject_hash", "report_hash", "spec_digest", "core_hash", "run_hash", "reference",
          "trace_hash", "source", "inputs", "kernel_hash", "comparator_hash", "check_hash")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def single(r):
    return r.get("mode") == "lake-build"


def expected_links(r):
    candidate = REPO + "/blob/" + r["head"] + "/submission/"
    base = REPO + "/blob/" + r["baseline"] + "/control/"
    links = {
        "result": "/#result=" + r["id"], "evidence": "/api/evidence/" + r["id"],
        "run": REPO + "/actions/runs/" + r["run"], "candidate": REPO + "/commit/" + r["head"],
        "baseline": REPO + "/commit/" + r["baseline"], "spec": base + "spec/" + r["claim"] + ".json",
        "bindings": base + "bindings/" + r["claim"] + ".json", "sources": base + "sources.json",
        "obligations": base + "obligations.json", "admission": candidate + "Admission.lean",
        "model": candidate + "Model.lean",
    }
    if not single(r):
        links["vectors"] = candidate + "vectors.json"
    if r["phase"] != "ADMIT":
        links["proof"] = candidate + "Proof.lean"
    if r.get("archive_commit") is not None:
        links["archive"] = REPO + "/tree/" + str(r["archive_commit"]) + "/evidence"
    return links


def check(doc, index=None, baseline=None):
    errors = []
    partial = []
    counts = doc["counts"]
    archive = doc.get("archive")
    summary = {
        "asof": doc.get("asof"), "visibleRuns": len(doc["runs"]),
        "visibleCertifiedRuns": sum(r["state"] == "CERTIFIED" for r in doc["runs"]),
        "activeByPolarity": dict(sorted(Counter(p["polarity"] for p in doc["proofs"]).items())),
        "historicalCertified": counts.get("certified"),
    }

    def require(test, message):
        if not test:
            errors.append(message)

    def keyed(values, key):
        table = {value[key]: value for value in values}
        require(len(table) == len(values), "DUPLICATE_" + key)
        return table

    def result_check(r):
        rid = r["id"]
        require(matches(r"R[0-9a-f]{32}", rid) and matches(r"[A-Z][A-Z0-9_-]{1,40}", r["claim"])
                and matches(r"[0-9]+", r["run"]), "IDENTITY " + rid)
        require(all(matches(r"[0-9a-f]{40}", r[k]) for k in ("baseline", "head")), "COMMIT " + rid)
        keys = BUILD_HASHES if single(r) else HASHES
        require(all(matches(r"[0-9a-f]{64}", r[k]) for k in keys), "DIGEST " + rid)
        if r.get("archive_commit") is not None:
            require(matches(r"[0-9a-f]{40}", r["archive_commit"]) and
                    r["archive_commit"] not in (r["baseline"], r["head"]), "ARCHIVE_PIN " + rid)
        require(r["links"] == expected_links(r), "PERMALINK " + rid)
        require(r["phase"] in GOALS and GOALS[r["phase"]] == r["polarity"] and
                r["variant"] == "NORMAL" and r["job_state"] == "ALL_GREEN" and
                (r["state"] == "CERTIFIED" or (r["state"] == "CONFLICT" and r["active"] == 0)),
                "CERTIFICATION " + rid)
        require(r["issues"] == [], "EVIDENCE " + rid)
        if single(r):
            require(r["build"] == 0 and r["no_sorry"] == 1 and
                    r["lean_version"] == "4.37.0", "BUILD " + rid)
        else:
            require(r["mismatch"] == 0 and r["cases"] >= 128 and
                    r["mutants"] >= 6 and len(r["coverage"]) >= 4 and
                    all(type(v) is int and v >= 32 for v in r["coverage"]), "DIFF " + rid)
            reviews = r["reviews"]
            require(len(reviews) == r["roles"] == len(ROLES) and {w["role"] for w in reviews} == ROLES
                    and all(w["bound"] == w["verified"] == 1 and 0 < w["consumed"] <= doc["asof"]
                            and w["evidence"] == r["run_hash"] for w in reviews), "REVIEWS " + rid)
        run = by_run.get(r["run"])
        require(run and run["result_id"] == rid and run["code"] == r["polarity"] and
                run["finished"] and all(run[k] == r[k] for k in
                ("claim", "phase", "state", "variant", "active", "attempt")), "RUN " + rid)
        if r["phase"] != "ADMIT":
            prior = subjects.get(r["prior"])
            binding = "environment" if single(r) else "core_hash"
            require(prior and single(prior) == single(r) and prior["polarity"] == "ADMITTED" and prior["claim"] == r["claim"] and
                    prior["baseline"] == r["baseline"] and prior[binding] == r[binding]
                    and (not r["active"] or prior["active"]), "PRIOR " + rid)
        else:
            require(r["prior"] is None, "UNEXPECTED_PRIOR " + rid)
        if r["parent_result"]:
            parent = results.get(r["parent_result"])
            require(parent and (parent["claim"], r["claim"]) in routes and
                    (not r["active"] or parent["active"]), "PARENT " + rid)

    if baseline is not None:
        require(doc.get("baseline") == baseline, "BASELINE_DRIFT")
    if not archive:
        partial.append("LEGACY_STATE_NO_TOTALS_OR_COMMIT_LINKS")
    elif not archive.get("full"):
        partial.append("PREVIEW_REQUEST_ARCHIVE_1")
        partial.extend(archive["truncated"])
        require(not archive["complete"] and not archive["issues"], "PREVIEW_STATUS")
    else:
        require(archive["schema"] == "archive/1" and archive["full"] is True and
                archive["complete"] is True and archive["truncated"] == [] and
                archive["issues"] == [], "ARCHIVE_STATUS")
        require(doc["phase"] in (1, 2) and matches(r"[a-f0-9]{40}", doc["baseline"]) and
                (counts["paths"] == 0 if doc.get("catalog") == [] else counts["paths"] > 27), "BASELINE")
        for key in SETS:
            require(isinstance(doc[key], list) and type(counts[key]) is int and
                    len(doc[key]) == counts[key], "COUNT_" + key)
        if "archived" in counts:
            pins = [r["archive_commit"] for r in doc["proofs"] + doc["withdrawn"] if r.get("archive_commit") is not None]
            require(len(pins) == len(set(pins)) == counts["archived"], "ARCHIVE_PINS")
        for kind in GOALS.values():
            require(counts[kind.lower()] == summary["activeByPolarity"].get(kind, 0), "COUNT_" + kind)
        require(sum(counts[k.lower()] for k in GOALS.values()) == counts["proofs"], "ACTIVE_TOTAL")
        require(summary["visibleCertifiedRuns"] == counts["certified"], "CERTIFIED_TOTAL")
        states = Counter(v["state"] for v in doc["runs"])
        require(states["PENDING"] == counts["pending"] and
                sum(states[x] for x in ("RUNNING", "PENDING", "QUEUED")) == counts["busy"], "BUSY_TOTAL")
        require(all(r["active"] == 1 for r in doc["proofs"]) and
                all(r["active"] == 0 for r in doc["withdrawn"]), "ACTIVE_FLAG")
        all_rows = doc["proofs"] + doc["withdrawn"]
        results = keyed(all_rows, "id")
        subjects = keyed(all_rows, "subject_hash")
        by_run = keyed([r for r in doc["runs"] if r["run"] is not None], "run")
        nodes = keyed(doc["nodes"], "id")
        routes = {(v["parent"], v["child"]) for v in doc["links"]}
        require(len(routes) == len(doc["links"]) and all(a in nodes and b in nodes and a != b
                for a, b in routes), "ROUTE_LINK")
        require(set(keyed(doc["queue"], "claim")) == set(nodes), "QUEUE_COVERAGE")
        roots = keyed(doc["budgets"], "root")
        require(all(n["root"] in roots for n in doc["nodes"]), "BUDGET_COVERAGE")
        if index is not None:
            local = keyed(index["claims"], "id")
            public = keyed(doc["catalog"], "id")
            wanted = {(c.get("parent") or c.get("formalizes"), c["id"]): (
                c.get("relation") if c.get("parent") else "FORMALIZES")
                for c in local.values() if c.get("parent") or c.get("formalizes")}
            require(local.keys() == nodes.keys() == public.keys(), "CATALOG_COVERAGE")
            if not local:
                require(all(counts.get(k, 0) == 0 for k in (*SETS, "conflicts", "archived", "results"))
                        and not doc.get("decompositions") and not doc.get("historicalDecompositions")
                        and not any(doc.get("strategy", {}).get(k) for k in ("cards", "choices", "leads")),
                        "STALE_EMPTY_CATALOG")
                require(doc.get("status", "COMPLETE") == "COMPLETE" and doc.get("alignedClaims", 0) == 0
                        and not doc.get("errors") and not doc.get("missing"), "EMPTY_CATALOG_STATUS")
            require(doc.get("assessment_mode") == "ACTIVE" and "assessments" in index
                    and "assessments" in doc, "ASSESSMENTS")
            require(eligible_claims(doc, local, index) == local.keys(), "ACTIVE_KEEP_ONLY")
            require(roots.keys() == {c["root"] for c in local.values()}, "ORPHAN_BUDGET")
            require(wanted == {(v["parent"], v["child"]): v["relation"] for v in doc["links"]},
                    "CATALOG_LINKS")
            for cid, claim in local.items():
                n = nodes.get(cid, {})
                require(all(public.get(cid, {}).get(k) == claim.get(k) for k in CAT_FIELDS),
                        "CATALOG_PIN " + cid)
                require(all(n.get(k) == claim[k] for k in ("root", "spec_digest", "scope",
                                                           "priority", "question", "title", "anchor")),
                        "NODE_PIN " + cid)
                budget = roots.get(claim["root"], {})
                require((budget.get("token_limit"), budget.get("cpu_limit")) ==
                        (claim["tokens"], claim["cpu"]), "BUDGET_PIN " + cid)
            require(all(v["claim"] in local for k in ("runs", "tracking") for v in doc[k]),
                    "ORPHAN_TASK")
            require(all(v["claim"] in local and v["phase"] in
                        ("ADMIT", "REPLAY", local[v["claim"]]["goal"]) for v in doc["queue"]),
                    "QUEUE_PHASE")
            for v in doc["queue"]:
                n = nodes.get(v["claim"], {})
                if n.get("stage") == "READY":
                    require(v["phase"] == "ADMIT" and not n.get("admitted") and not n.get("result_id"),
                            "STALE_READY " + v["claim"])
        historical = [r for r in all_rows if not single(r)]
        require(len(results) == counts["results"] and counts["receipts"] == len(ROLES)*len(historical)
                and counts["activeReceipts"] == len(ROLES)*sum(r["active"] for r in historical),
                "RECEIPT_TOTAL")
        require(all(r["claim"] in nodes for r in all_rows), "UNBOUND_RESULT")
        for row in all_rows:
            result_check(row)
        for run in doc["runs"]:
            rid = run["result_id"]
            require((rid is not None) == (run["state"] in ("CERTIFIED", "CONFLICT")) and
                    (not rid or results.get(rid, {}).get("run") == run["run"]), "RESULT_OF_RUN")
        for n in doc["nodes"]:
            if n["stage"] in ("PROVED", "REFUTED", "ADMITTED"):
                r = results.get(n["admitted"] if n["stage"] == "ADMITTED" else n["result_id"])
                require(r and r["active"] == 1 and r["claim"] == n["id"] and
                        r["polarity"] == n["stage"], "NODE " + n["id"])
        for d in doc["digests"]:
            r = results.get(d["id"])
            require(r and r["active"] == 1 and d["kind"] == r["polarity"] and
                    d["claim"] == r["claim"], "DIGEST_ORIGIN")
        cases = keyed(doc["counterexamples"] + doc["withdrawnCases"], "id")
        require(Counter(g["origin"] for g in doc["counterexamples"]) ==
                Counter(r["id"] for r in doc["proofs"] if not single(r) and r["polarity"] == "REFUTED"), "REFUTATION_COVERAGE")
        for key, active in (("counterexamples", 1), ("withdrawnCases", 0)):
            for g in doc[key]:
                r = results.get(g["origin"])
                require(r and r["active"] == active and r["claim"] == g["claim"] and
                        r["polarity"] == "REFUTED" and r["trace_hash"] == g["trace_hash"], "REGRESSION_ORIGIN")
        require(len({(x["result"], x["regression"]) for x in doc["replays"]}) == counts["replays"],
                "DUPLICATE_REPLAY")
        for x in doc["replays"]:
            g, r = cases.get(x["regression"]), results.get(x["result"])
            require(g and r and g["trace_hash"] == x["evidence"] == r["trace_hash"] and
                    x["disposition"] == ("STILL_BAD" if g["claim"] == r["claim"] else "SOURCE_REPLAYED"),
                    "REPLAY_ORIGIN")
    if index is not None:
        summary["alignedClaims"] = 0 if errors or partial else len(index["claims"])
    return {"status": "INVALID" if errors else "INCOMPLETE" if partial else "COMPLETE",
            **summary, "missing": partial, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", nargs="?", type=Path, help="Public archive JSON. Defaults to stdin.")
    parser.add_argument("--index", type=Path, help="Require exact active KEEP catalog and grade pins")
    parser.add_argument("--baseline", help="Require this main commit")
    args = parser.parse_args()
    path = args.snapshot
    try:
        raw = path.read_bytes() if path else sys.stdin.buffer.read()
        index = json.loads(args.index.read_bytes(), object_pairs_hook=unique_object) if args.index else None
        report = check(json.loads(raw, object_pairs_hook=unique_object), index, args.baseline)
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError, RecursionError) as exc:
        report = {"status": "INVALID", "errors": ["INPUT_" + type(exc).__name__]}
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return {"INVALID": 1, "INCOMPLETE": 2, "COMPLETE": 0}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
