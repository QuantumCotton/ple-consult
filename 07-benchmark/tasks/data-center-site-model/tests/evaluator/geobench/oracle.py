"""Metered, redacted verifier oracle -- scored protocol.

Levels: L1 (scored default: verdict + failing constraint ids, with
composite constraints expanded as c12[c1,c8]), L0 (ablation: verdict
only), L2 (development: full diagnostics).

Graded artifact: grade() scores the BEST layout among all
oracle-checked layouts plus the final submission, ordered by
(layer reached, constraint-satisfaction fraction, -objective).
Reported per run: pass@k, best_fraction@k, first_feasible_call.
"""

from .verify import verify, redact, DIAG_LEVELS


class BudgetExhausted(RuntimeError):
    pass


def _score_key(report):
    """Lexicographic quality of a full report. Higher is better."""
    v = report["verdict"]
    layer = {"SCHEMA_INVALID": 0, "GEOMETRY_INVALID": 1,
             "INFEASIBLE": 2, "FEASIBLE": 3}.get(v, 0)
    l3 = report["layers"].get("3_constraints", {})
    frac = l3.get("fraction", 0.0)
    obj = report["layers"].get("4_objective", {}).get("weighted_total")
    neg_obj = -obj if obj is not None else float("-inf")
    return (layer, frac, neg_obj)


class MeteredOracle:
    def __init__(self, instance: dict, budget: int = 20, level: str = "L1"):
        if level not in DIAG_LEVELS:
            raise ValueError(f"level must be one of {DIAG_LEVELS}")
        self.instance = instance
        self.budget = budget
        self.level = level
        self.calls = 0
        self.history = []          # [{"call", "verdict", "fraction"}]
        self._checked = []         # [(full_report, layout)]

    def remaining(self) -> int:
        return self.budget - self.calls

    def check(self, layout: dict) -> dict:
        if self.calls >= self.budget:
            raise BudgetExhausted(
                f"verifier budget of {self.budget} calls exhausted")
        self.calls += 1
        full = verify(layout, self.instance)
        self._checked.append((full, layout))
        self.history.append({
            "call": self.calls, "verdict": full["verdict"],
            "fraction": full["layers"].get("3_constraints",
                                           {}).get("fraction")})
        return redact(full, self.level)

    def grade(self, final_layout: dict | None = None) -> dict:
        """Score the best of {checked layouts} + {final submission}."""
        pool = list(self._checked)
        if final_layout is not None:
            pool.append((verify(final_layout, self.instance), final_layout))
        if not pool:
            return {"verdict": "NO_SUBMISSION", "oracle_calls_used": 0}
        best_report, best_layout = max(pool, key=lambda p: _score_key(p[0]))
        layer, frac, _ = _score_key(best_report)
        first_feasible = next((h["call"] for h in self.history
                               if h["verdict"] == "FEASIBLE"), None)
        # final submission counts at call budget+0 position if it alone
        # is feasible and nothing checked was
        final_feasible = (final_layout is not None
                          and pool[-1][0]["verdict"] == "FEASIBLE")
        eff_first = first_feasible if first_feasible is not None else (
            self.calls + 1 if final_feasible else None)
        ks = list(range(1, self.budget + 1))
        pass_curve = {k: bool(eff_first is not None and eff_first <= k)
                      for k in ks}
        auc = (sum(1 for k in ks if pass_curve[k]) / len(ks)) if ks else 0.0
        ref_cost = self.instance.get("objective", {}).get("reference_cost")
        obj = best_report["layers"].get("4_objective", {})
        quality = None
        if layer == 3 and ref_cost and obj.get("weighted_total"):
            quality = round(ref_cost / obj["weighted_total"], 3)
        best_report = dict(best_report)
        best_report.update({
            "graded_artifact": "best of checked + final",
            "oracle_calls_used": self.calls,
            "oracle_level": self.level,
            "oracle_history": self.history,
            "metrics": {
                "pass": layer == 3,
                "best_fraction": frac if layer >= 2 else 0.0,
                "best_layer": ["schema", "geometry", "constraints",
                               "feasible"][layer],
                "first_feasible_call": eff_first,
                "pass_at_k": pass_curve,
                "auc_pass_at_k": round(auc, 3),   # primary metric
                "pass_at_5": pass_curve.get(5, False),
                "quality": quality,  # reference_cost / achieved cost, passes only
            },
            "best_layout": best_layout,
        })
        return best_report


def aggregate_runs(grades: list[dict]) -> dict:
    """Mean pass@k curve, AUC, pass@5, and mean quality over runs."""
    if not grades:
        return {}
    ms = [g["metrics"] for g in grades]
    ks = sorted(ms[0]["pass_at_k"], key=int)
    curve = {k: sum(m["pass_at_k"][k] for m in ms) / len(ms) for k in ks}
    qs = [m["quality"] for m in ms if m.get("quality")]
    return {"n_runs": len(ms),
            "pass_at_k_mean": curve,
            "auc_pass_at_k_mean": round(sum(m["auc_pass_at_k"]
                                            for m in ms) / len(ms), 3),
            "pass_at_5_rate": sum(1 for m in ms if m["pass_at_5"]) / len(ms),
            "quality_mean": round(sum(qs) / len(qs), 3) if qs else None}
