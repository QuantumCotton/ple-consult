"""Regrading harness + spec mutation probe.

regrade_dir(): run full L2 grading over a directory of submitted layouts
(one JSON per attempt) and bucket failures:
  c7 -> graph_vocabulary | connectivity | length_bound | attachment
  c12 -> inner cause ids (phase1:cX) | phase1-schema | phase1-geometry

mutation_probe(): submit semantically-equivalent-but-differently-worded
variants of the KNOWN-GOOD reference. Any failure here is a spec gap
(the prose/schema did not pin down what the checker requires), not an
agent failure. Any PASS on a semantically NON-compliant variant is a
checker loophole. Both are printed with classification.
"""

import sys
import os
import json
import copy
import glob
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from geobench.verify import verify

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------ buckets

def bucket_c7(violations):
    out = set()
    for v in violations:
        d = v["detail"]
        if "graph edge" in d or "missing" in d and "edge" in d:
            out.add("graph_vocabulary")
        elif "not connected" in d:
            out.add("connectivity")
        elif "lower bound" in d:
            out.add("length_bound")
        elif "attaches" in d or "no mv" in d:
            out.add("attachment")
        else:
            out.add("other")
    return sorted(out)


def bucket_c12(violations):
    out = set()
    for v in violations:
        item = v["item"]
        if item.startswith("phase1:"):
            out.add(item.split(":")[1])
        elif "schema" in v["detail"]:
            out.add("phase1-schema")
        elif "geometry" in v["detail"]:
            out.add("phase1-geometry")
        else:
            out.add("other")
    return sorted(out)


def regrade_dir(layout_dir: str, inst_path: str):
    inst = json.load(open(inst_path))
    rows = []
    for p in sorted(glob.glob(os.path.join(layout_dir, "*.json"))):
        r = verify(json.load(open(p)), inst)
        row = {"file": os.path.basename(p), "verdict": r["verdict"]}
        l3 = r["layers"].get("3_constraints", {})
        for c in l3.get("per_constraint", []):
            if c["pass"]:
                continue
            if c["id"] == "c7":
                row["c7"] = bucket_c7(c["violations"])
            elif c["id"] == "c12":
                row["c12"] = bucket_c12(c["violations"])
            else:
                row.setdefault("other_fails", []).append(c["id"])
        rows.append(row)
    return rows


# ------------------------------------------------------ mutation probe

def _load(iid):
    inst = json.load(open(os.path.join(
        HERE, f"instances/{iid}_instance.json")))
    ref_id = "t3_001" if iid.startswith("t3") else "t2_001"
    ref = json.load(open(os.path.join(
        HERE, f"instances/{ref_id}_reference.json")))
    return inst, ref


def mutation_probe(iid="t3_101"):
    """Each mutation: (name, semantically_compliant?, mutate_fn)."""
    inst, ref = _load(iid)

    def m_edge_type_power(L):
        for e in L["graph"]["edges"]:
            if e["type"] == "power_feed":
                e["type"] = "power"          # same meaning, other word
        return L

    def m_no_via(L):
        for e in L["graph"]["edges"]:
            e.pop("via", None)               # geometry unambiguous anyway
        return L

    def m_reversed_edges(L):
        for e in L["graph"]["edges"]:
            e["u"], e["v"] = e["v"], e["u"]  # undirected in meaning
        return L

    def m_single_trunk(L):
        # one continuous polyline entry->sub->hall replacing two feeds
        L["networks"] = [n for n in L["networks"]
                         if n["id"] not in ("mv_utility", "mv_dh1")]
        L["networks"].append({
            "id": "mv_trunk", "type": "mv_power", "width_m": 0, "phase": 1,
            "geom": [[340, 130], [315, 130], [315, 88], [304, 88],
                     [304, 70], [285, 70], [240, 70]]})
        for e in L["graph"]["edges"]:
            if e.get("via") in ("mv_utility", "mv_dh1"):
                e["via"] = "mv_trunk"
        return L

    def m_all_phase1(L):
        # NON-compliant: builds phase-2 hall in phase 1 to dodge c12
        for b in L["buildings"]:
            b["phase"] = 1
        for n in L["networks"]:
            n["phase"] = 1
        return L

    muts = [
        # Vocabulary the checker requires; the output schema states both
        # (the 'power_feed' edge type and 'via'), so
        # violating them is a (documented) submission error.
        ("edge type 'power' vs published 'power_feed' (disclosed v0.5)",
         False, m_edge_type_power),
        ("missing 'via' (required by published schema, v0.5)", False,
         m_no_via),
        ("edge u/v reversed (undirected meaning)", True, m_reversed_edges),
        ("single trunk (20% longer MV: must fail design-to-cost)", False,
         m_single_trunk),
        ("everything tagged phase 1 (dodges phasing)", False, m_all_phase1),
    ]
    print(f"mutation probe on {iid} (reference is known-FEASIBLE):")
    findings = []
    for name, compliant, fn in muts:
        L = fn(copy.deepcopy(ref))
        r = verify(L, inst)
        ok = r["verdict"] == "FEASIBLE"
        if compliant and not ok:
            kind = "SPEC GAP"
            fails = [c["id"] for c in
                     r["layers"].get("3_constraints", {})
                     .get("per_constraint", []) if not c["pass"]]
            detail = f"correct design fails {fails}"
        elif (not compliant) and ok:
            kind = "CHECKER LOOPHOLE"
            detail = "non-compliant design passes"
        else:
            kind = "ok"
            detail = r["verdict"]
        findings.append((kind, name))
        print(f"  [{kind:16s}] {name} -> {detail}")
    return findings


if __name__ == "__main__":
    if len(sys.argv) > 2:
        for row in regrade_dir(sys.argv[1], sys.argv[2]):
            print(json.dumps(row))
    else:
        mutation_probe(sys.argv[1] if len(sys.argv) > 1 else "t3_101")
