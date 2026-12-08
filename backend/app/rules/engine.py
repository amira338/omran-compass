"""Compare extracted requirements across guides and classify. The agent never resolves conflicts."""
from collections import defaultdict

from app.core.schemas import Finding, Requirement, Verdict


def classify(requirements: list[Requirement]) -> list[Finding]:
    by_metric: dict[str, list[Requirement]] = defaultdict(list)
    for r in requirements:
        by_metric[r.metric].append(r)

    findings = []
    for metric, reqs in by_metric.items():
        values = {(r.operator, r.value) for r in reqs}
        if len(values) == 1:
            verdict = Verdict.consistent
            reason = "جميع الأدلة السارية تتفق على نفس القيمة."
        elif len({r.operator for r in reqs}) > 1:
            verdict = Verdict.needs_interpretation
            reason = "صيغ الاشتراط مختلفة (حد أعلى/أدنى) ولا يمكن المقارنة آلياً."
        else:
            verdict = Verdict.conflicting
            srcs = "، ".join(f"{r.citation.guide_name} م{r.citation.article}: {r.value}" for r in reqs)
            reason = f"قيم مختلفة بين الأدلة ({srcs}). يُحال للجهة المختصة."
        findings.append(Finding(metric=metric, verdict=verdict, requirements=reqs, reason=reason))
    return findings
