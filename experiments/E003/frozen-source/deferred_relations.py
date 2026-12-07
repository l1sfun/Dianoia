"""Resolve document-local relations from explicit, source-backed facts."""

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class SourceSpan:
    start: int
    text: str

    def record(self):
        return {"start": self.start, "end": self.start + len(self.text), "text": self.text}


@dataclass(frozen=True)
class Relation:
    operator: str
    inputs: tuple
    source: SourceSpan


class EvidenceGraph:
    def __init__(self):
        self.facts = defaultdict(dict)
        self.choices = defaultdict(dict)
        self.relations = defaultdict(list)

    def assert_value(self, slot, value, source):
        self.facts[slot].setdefault(value, set()).add(source)

    def offer(self, slot, value, source):
        self.choices[slot].setdefault(value, set()).add(source)

    def relate(self, slot, operator, inputs, source):
        self.relations[slot].append(Relation(operator, tuple(inputs), source))

    def resolve(self, slot, operations=None, *, closed=True):
        """Derive from the evidence seen so far. Never commit a guess as a fact."""
        operations = {"identity": lambda value: value, **(operations or {})}
        remaining = 512

        def alternatives(values):
            return [{"value": value, "evidence": [source.record() for source in sorted(values[value])]}
                    for value in sorted(values, key=str)]

        def visit(target, active):
            nonlocal remaining
            remaining -= 1
            if remaining < 0:
                return {"status": "insufficient_evidence", "reason": "inference_budget"}
            if target in active:
                return {"status": "pending", "reason": "cyclic_dependency", "missing": [target]}
            candidates = self.choices.get(target, {})
            if len(candidates) > 1:
                return {"status": "ambiguous", "candidates": sorted(candidates, key=str),
                        "candidate_evidence": alternatives(candidates),
                        "sources": set().union(*candidates.values())}
            proofs = {value: set(spans) for value, spans in self.facts.get(target, {}).items()}
            for value, spans in candidates.items():
                proofs.setdefault(value, set()).update(spans)
            blocks = []
            for relation in self.relations.get(target, ()):
                inputs = [visit(v, active | {target}) for v in relation.inputs]
                blocked = next((r for r in inputs if r["status"] != "understood"), None)
                if blocked is not None:
                    blocks.append({**blocked, "sources": blocked.get("sources", set()) | {relation.source}})
                    continue
                value = operations[relation.operator](*(r["value"] for r in inputs))
                sources = {relation.source}.union(*(r["sources"] for r in inputs))
                if value is None:
                    blocks.append({"status": "insufficient_evidence", "reason": "invalid_relation_value",
                                   "sources": sources})
                else:
                    proofs.setdefault(value, set()).update(sources)
            if len(proofs) > 1:
                return {"status": "insufficient_evidence", "reason": "conflicting_evidence",
                        "candidates": sorted(proofs, key=str), "candidate_evidence": alternatives(proofs),
                        "sources": set().union(*proofs.values())}
            critical = next((block for block in blocks if block.get("reason") in (
                "cyclic_dependency", "conflicting_evidence", "invalid_relation_value", "inference_budget")), None)
            if critical is not None:
                return critical
            if proofs:
                value, sources = next(iter(proofs.items()))
                return {"status": "understood", "value": value, "sources": sources}
            for state in ("ambiguous", "insufficient_evidence", "pending"):
                found = next((r for r in blocks if r["status"] == state), None)
                if found is not None:
                    return found
            return {"status": "pending", "reason": "missing_evidence", "missing": [target]}

        result = visit(slot, set())
        if result["status"] == "pending" and closed:
            result["status"] = "insufficient_evidence"
        result["evidence"] = [span.record() for span in sorted(result.pop("sources", ()))]
        return result
