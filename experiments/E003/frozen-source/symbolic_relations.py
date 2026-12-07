"""Scoped, evidence-backed predicates and declarative rules for Dianoia."""

from collections import defaultdict, deque
from dataclasses import dataclass

from deferred_relations import SourceSpan


@dataclass(frozen=True, order=True)
class Var:
    name: str


@dataclass(frozen=True)
class Atom:
    predicate: str
    args: tuple

    def __post_init__(self):
        if not self.predicate or not isinstance(self.args, tuple) or not self.args:
            raise ValueError("invalid_predicate")
        if any(type(term) not in (str, int, Var) for term in self.args):
            raise ValueError("invalid_term")

    @property
    def variables(self):
        return {term for term in self.args if isinstance(term, Var)}

    def record(self):
        return {"predicate": self.predicate, "args": list(self.args)}


@dataclass(frozen=True)
class Fact:
    """An observed affirmation or explicit denial inside one context."""

    atom: Atom
    scope: str
    sources: tuple[SourceSpan, ...]
    asserted: bool = True

    def __post_init__(self):
        if self.atom.variables or not self.scope or not self.sources:
            raise ValueError("fact_requires_scope_ground_terms_and_evidence")


@dataclass(frozen=True)
class Rule:
    name: str
    head: Atom
    body: tuple[Atom, ...]

    def __post_init__(self):
        if not self.name or not self.body or not self.head.variables.issubset(
                set().union(*(atom.variables for atom in self.body))):
            raise ValueError("rule_requires_bound_head")


class BudgetExceeded(Exception):
    pass


class SymbolicRelations:
    """Evaluate one observation scope. Hypotheses never modify the observations."""

    def __init__(self, facts=(), rules=()):
        self.facts = tuple(facts)
        self.rules = tuple(rules)
        if len({rule.name for rule in self.rules}) != len(self.rules):
            raise ValueError("duplicate_rule_name")
        self.arities = {}
        for atom in (fact.atom for fact in self.facts):
            self._register(atom)
        for rule in self.rules:
            for atom in (rule.head, *rule.body):
                self._register(atom)

    def _register(self, atom):
        if self.arities.setdefault(atom.predicate, len(atom.args)) != len(atom.args):
            raise ValueError("inconsistent_predicate_arity")

    @staticmethod
    def _join(patterns, index, tick):
        rows = [({}, ())]
        for pattern in patterns:
            joined = []
            for variables, proof in rows:
                for known in index.get(pattern.predicate, ()):
                    tick()
                    if len(pattern.args) != len(known.args):
                        continue
                    candidate = dict(variables)
                    for expected, value in zip(pattern.args, known.args):
                        if isinstance(expected, Var):
                            if candidate.setdefault(expected, value) != value:
                                break
                        elif value != expected:
                            break
                    else:
                        joined.append((candidate, (*proof, known)))
            if not joined:
                return []
            rows = joined
        return rows

    def solve(self, patterns, select, *, scope, unique=(), closed=True, budget=5000):
        """Select bindings, preserving unique variables when measuring ambiguity."""
        patterns, select, unique = tuple(patterns), tuple(select), tuple(unique)
        projection = (*select, *unique)
        if (not patterns or not select or not scope or not 1 <= budget <= 100000
                or any(not isinstance(term, Var) for term in projection)
                or not set(projection).issubset(set().union(*(atom.variables for atom in patterns)))):
            raise ValueError("invalid_query")
        for atom in patterns:
            if self.arities.get(atom.predicate, len(atom.args)) != len(atom.args):
                raise ValueError("query_arity_mismatch")
        remaining = budget

        def tick():
            nonlocal remaining
            remaining -= 1
            if remaining < 0:
                raise BudgetExceeded

        supports, denied, derived, index = {}, {}, {}, defaultdict(list)
        for fact in self.facts:
            if fact.scope != scope:
                continue
            table = supports if fact.asserted else denied
            table.setdefault(fact.atom, set()).update(fact.sources)
        for atom in supports:
            index[atom.predicate].append(atom)

        def proof(atoms):
            trace, seen = [], set()
            agenda = deque(atoms)
            while agenda:
                atom = agenda.popleft()
                if atom in seen:
                    continue
                seen.add(atom)
                if atom in supports:
                    trace.append({"fact": atom.record(), "evidence": [span.record() for span in sorted(supports[atom])]})
                else:
                    rule, inputs = derived[atom]
                    trace.append({"derived": atom.record(), "rule": rule, "from": [item.record() for item in inputs]})
                    agenda.extend(inputs)
            return trace

        try:
            while True:
                fresh = {}
                admissible = {key: [atom for atom in rows if atom not in denied] for key, rows in index.items()}
                for rule in self.rules:
                    for bindings, inputs in self._join(rule.body, admissible, tick):
                        head = Atom(rule.head.predicate, tuple(bindings.get(term, term) for term in rule.head.args))
                        if head not in derived and head not in supports:
                            fresh.setdefault(head, (rule.name, inputs))
                if not fresh:
                    break
                derived.update(fresh)
                for atom in fresh:
                    index[atom.predicate].append(atom)
            matches, conflicts = {}, set()
            for variables, atoms in self._join(patterns, index, tick):
                contested = set(atoms).intersection(denied)
                if contested:
                    conflicts.update(contested)
                    continue
                projected = tuple(variables[term] for term in projection)
                if projected not in matches:
                    matches[projected] = {"bindings": {term.name: variables[term] for term in projection},
                                          "proof": proof(atoms)}
        except BudgetExceeded:
            return {"status": "insufficient_evidence", "reason": "relation_budget", "scope": scope}
        if conflicts:
            details = [{"fact": atom.record(), "support": proof([atom]),
                        "contradiction": [span.record() for span in sorted(denied[atom])]}
                       for atom in sorted(conflicts, key=repr)]
            return {"status": "insufficient_evidence", "reason": "conflicting_evidence",
                    "scope": scope, "conflicts": details}
        if not matches:
            return {"status": "insufficient_evidence" if closed else "pending",
                    "reason": "no_supported_binding", "scope": scope}
        return {"status": "understood" if len(matches) == 1 else "ambiguous", "scope": scope,
                "solutions": list(matches.values())}
