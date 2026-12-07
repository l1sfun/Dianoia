"""Goal-free, bounded induction of scoped symbolic rules from observations."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations, permutations
import json

from symbolic_relations import Atom, Rule, Var


@dataclass(frozen=True, order=True)
class Pattern:
    body: tuple
    head: tuple

    @property
    def identity(self):
        payload = json.dumps((self.body, self.head), ensure_ascii=False, separators=(",", ":"))
        return "induced." + sha256(payload.encode()).hexdigest()[:16]

    def record(self):
        return {"id": self.identity, "body": self.body, "head": self.head}

    @classmethod
    def from_record(cls, record):
        body = tuple((name, tuple(args)) for name, args in record["body"])
        name, args = record["head"]
        result = cls(body, (name, tuple(args)))
        if result.identity != record["id"]:
            raise ValueError("rule_identity_mismatch")
        return result

    def compile(self):
        def translate(atom):
            name, terms = atom
            return Atom(name, tuple(Var(f"v{i}") for i in terms))
        return Rule(self.identity, translate(self.head), tuple(map(translate, self.body)))


@dataclass(frozen=True)
class Observation:
    context: str
    scene: str
    facts: tuple[Atom, ...]


def abstract(body, head):
    """Replace repeated observed objects with shared variables."""
    candidates = []
    for ordered in permutations(body):
        variables = {}

        def encode(atom):
            return atom.predicate, tuple(variables.setdefault(t, len(variables)) for t in atom.args)

        patterns = tuple(encode(atom) for atom in ordered)
        candidates.append(Pattern(patterns, encode(head)))
    return min(candidates)


def discover(observations, *, search_budget=10000, candidate_limit=128):
    """Enumerate connected, one-/two-premise rules using observed conclusions."""
    candidates, examined = {}, 0
    for observation in observations:
        facts = tuple(dict.fromkeys(observation.facts))
        facts = tuple(sorted(facts, key=lambda fact: (fact.predicate, repr(fact.args))))
        if any(fact.variables for fact in facts):
            raise ValueError("discovery_requires_ground_observations")
        for size in (1, 2):
            for body in combinations(facts, size):
                examined += 1
                if examined > search_budget:
                    return candidates, search_budget, True
                objects = set().union(*(set(atom.args) for atom in body))
                if len(objects) > 3 or (size == 2 and not set(body[0].args).intersection(body[1].args)):
                    continue
                for fact in facts:
                    examined += 1
                    if examined > search_budget:
                        return candidates, search_budget, True
                    if fact in body or not set(fact.args).issubset(objects):
                        continue
                    pattern = abstract(body, fact)
                    if pattern not in candidates and len(candidates) >= candidate_limit:
                        return candidates, examined, True
                    witness = {"context": observation.context, "scene": observation.scene,
                               "body": [atom.record() for atom in body], "head": fact.record()}
                    candidates.setdefault(pattern, []).append(witness)
    return candidates, examined, False


def _verdict(rows, context, discovery_scenes, min_scenes, min_support):
    scenes = set()
    support, refute, unknown = 0, 0, 0
    seen = set()
    for row in rows:
        scene = row["scene"]
        if row["context"] != context or scene in discovery_scenes or not row.get("source"):
            raise ValueError("verification_evidence_not_independent")
        key = (scene, tuple(row["binding"]))
        if key in seen:
            raise ValueError("duplicate_grounding")
        seen.add(key)
        verdict = row["head_truth"]
        if verdict is True:
            support += 1
            scenes.add(scene)
        elif verdict is False:
            refute += 1
        elif verdict is None:
            unknown += 1
        else:
            raise ValueError("invalid_evidence_verdict")
    status = "refuted" if refute else "verified" if not unknown and (
        support >= min_support and len(scenes) >= min_scenes) else "pending"
    return {"status": status, "support": support, "refute": refute, "unknown": unknown,
            "supporting_scenes": sorted(scenes), "evidence": rows}


def inquire(observations, verify, *, min_scenes=3, min_support=6, max_checks=32):
    """Verify candidate rules; only validated rules become usable in their scope."""
    observations = tuple(observations)
    if min_scenes < 2 or min_support < min_scenes or max_checks < 1:
        raise ValueError("invalid_inquiry_budget")
    contexts = sorted({item.context for item in observations})
    discovery_scenes = {item.scene for item in observations}
    candidates, examined, limited = discover(observations)
    report = {"observed_contexts": contexts, "search_steps": examined, "search_limited": limited,
              "verification_calls": 0, "hypotheses": [], "learned_rules": []}
    for pattern, witnesses in sorted(candidates.items()):
        global_witnesses = {row["context"] for row in witnesses}
        decisions = {}
        for context in contexts:
            if report["verification_calls"] == max_checks:
                decisions[context] = {"status": "pending", "reason": "verification_budget"}
                continue
            rows = verify(pattern, context)
            report["verification_calls"] += 1
            decisions[context] = _verdict(rows, context, discovery_scenes, min_scenes, min_support)
        states = {context: decision["status"] for context, decision in decisions.items()}
        universal = states and set(states.values()) == {"verified"}
        refuted = "refuted" in states.values()
        retained = contexts if universal else [
            context for context, state in states.items()
            if refuted and state == "verified" and context in global_witnesses]
        entry = {"pattern": pattern.record(), "discovery": witnesses, "validation": decisions,
                 "status": "verified" if universal else "scope_restricted" if retained else
                           "refuted" if refuted else "pending"}
        report["hypotheses"].append(entry)
        if retained:
            # Even fully verified rules apply only within the observed contexts.
            report["learned_rules"].append({"pattern": pattern.record(), "contexts": retained})
    return report


def active_rules(learned, context):
    return [Pattern.from_record(entry["pattern"]).compile()
            for entry in learned if context in entry["contexts"]]
