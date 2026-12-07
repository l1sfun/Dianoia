"""E003: causal tests of rule-derived evidence opening a new rule frontier."""

import argparse
from pathlib import Path
import random

from deferred_relations import SourceSpan
from primary_training import ROOT, read, sha, write
from symbolic_relations import Atom, Fact, SymbolicRelations, Var
from symbolic_rule_inquiry import Observation, active_rules, inquire
from symbolic_rule_inquiry_study import Verifier, evaluate_case


SEEDS = (167, 289, 419, 557, 719, 953)
PRIOR = ROOT / "artifacts/dianoia-rule-inquiry-20261204-001"
SOURCES = ("symbolic_relations.py", "deferred_relations.py", "symbolic_rule_inquiry.py",
           "symbolic_rule_inquiry_study.py", "symbolic_rule_recursion_study.py")


def make_fixtures():
    discovery, verification, questions, targets = {}, {}, {}, {}
    for seed in SEEDS:
        rng = random.Random(seed)
        p, q, r, s, t, u, v = [f"r_{n:010x}" for n in rng.sample(range(16**10), 7)]
        scope = f"c_{rng.randrange(16**5):05x}"
        one = ((p, 0, 1), (q, 1, 2), (r, 0, 2))
        two = ((r, 0, 1), (s, 0, 2), (t, 1, 2))
        three = ((t, 0, 2), (u, 1, 2), (v, 0, 1))
        families = (one, two, three)
        base = [(p, 0, 1), (q, 1, 2)]
        follow = [*base, (s, 0, 3)]
        full = [*follow, (u, 4, 3)]

        def instance(identity, rows):
            # Names vary across splits and are unrelated to their roles.
            positions = [f"{identity}.e{n}" for n in range(12)]
            random.Random(identity).shuffle(positions)
            return [[name, positions[a], positions[b]] for name, a, b in rows], positions

        for negative in (False, True):
            trial = f"{seed}.{int(negative)}"
            discovery[trial], verification[trial], questions[trial] = [], [], []
            targets[trial] = {"families": families, "negative_second_rule": negative}
            for depth, atoms in enumerate((one, (*follow, (t, 2, 3)), (*full, (v, 2, 4)))):
                for i in range(2):
                    identity = f"{seed}.d{depth}.{i}"
                    data, _ = instance(identity, atoms)
                    discovery[trial].append({"id": identity, "context": scope, "facts": data})
            for depth, family in enumerate(families):
                counterexample_scene = negative and depth == 1
                for i in range(4 if counterexample_scene else 3):
                    identity = f"{seed}.v{depth}.{i}"
                    # Some blocks have a directly observed full instance.
                    # Others contradict the tempting reversed implications.
                    blocks = ((0, 1, 2), (0, 1, 2), (0, 2), (1, 2))
                    if i == 3:
                        blocks = ((0, 1),)
                    atoms = [(family[j][0], block * 3 + family[j][1], block * 3 + family[j][2])
                             for block, which in enumerate(blocks) for j in which]
                    data, positions = instance(identity, atoms)
                    verification[trial].append({"id": identity, "context": scope, "nodes": positions,
                                                "facts": data, "masked": False})
            stages = ((base, (r, 0, 2)), (follow, (t, 2, 3)), (full, (v, 2, 4)))
            for depth, (facts, target) in enumerate(stages):
                for i in range(2):
                    identity = f"{seed}.h{depth}.{i}"
                    data, _ = instance(identity, [*facts, target])
                    questions[trial].append({"id": identity, "context": scope, "facts": data[:-1],
                                             "query": data[-1], "depth": depth + 1,
                                             "head_true": not negative or depth == 0})
    return discovery, verification, questions, targets


def freeze(output):
    output.mkdir(parents=True, exist_ok=False)
    (output / "sources").mkdir()
    for name in SOURCES:
        (output / "sources" / name).write_bytes((ROOT / name).read_bytes())
    files = ("discovery.json", "verification.private.json", "transfer.private.json", "targets.private.json")
    for name, data in zip(files, make_fixtures(), strict=True):
        write(output / name, data)
    write(output / "protocol.json", {
        "sources_sha256": {name: sha(ROOT / name) for name in SOURCES},
        "inputs_sha256": {name: sha(output / name) for name in files},
        "previous_experiment_sha256": sha(PRIOR / "result.json"), "seeds": SEEDS,
        "rounds": 3, "rule_verifier_budget_per_round": 64,
        "discovery_prior": "已有一/二前提、最多三个共享变量的候选生成器。定时探索三轮，无目标谓词、问题或规则。",
        "isolation": "仅以真实观察与带推导证据的临时结论生成候选。独立验证的前提和结论都来自验证世界的直接记录。",
        "controls": ["固定初始观察视图", "屏蔽并恢复首轮新规则", "屏蔽第二轮新规则", "独立世界提供反例"],
    })


def observations_from(rows):
    return tuple(Observation(row["context"], row["id"],
                             tuple(Atom(name, (a, b)) for name, a, b in row["facts"])) for row in rows)


def expand(observations, learned):
    expanded, derived = [], {}
    for item in observations:
        rules = active_rules(learned, item.context)
        if not rules:
            expanded.append(item)
            continue
        facts = tuple(Fact(atom, item.scene, (SourceSpan(i, f"{item.scene}.fact.{i}"),))
                      for i, atom in enumerate(item.facts))
        model = SymbolicRelations(facts, rules)
        known = set(item.facts)
        for predicate, arity in sorted({(rule.head.predicate, len(rule.head.args)) for rule in rules}):
            variables = tuple(Var(f"v{i}") for i in range(arity))
            resolution = model.solve([Atom(predicate, variables)], variables, scope=item.scene)
            if resolution.get("reason") == "relation_budget":
                raise ValueError("expansion_budget_exhausted")
            for solution in resolution.get("solutions", []):
                args = tuple(solution["bindings"][v.name] for v in variables)
                atom = Atom(predicate, args)
                if atom in known:
                    continue
                known.add(atom)
                derived[(item.scene, predicate, args)] = solution["proof"]
        expanded.append(Observation(item.context, item.scene,
                                    tuple(sorted(known, key=lambda atom: (atom.predicate, repr(atom.args))))))
    return expanded, derived


def tick(raw, verifier, previous, *, mask=(), feedback=True):
    prior_rules = {entry["pattern"]["id"]: entry for entry in previous}
    active = [entry for identifier, entry in prior_rules.items() if identifier not in mask]
    candidate_input, provenance = expand(raw, active) if feedback else (raw, {})
    report = inquire(candidate_input, verifier.observe, max_checks=64)
    for hypothesis in report["hypotheses"]:
        for witness in hypothesis["discovery"]:
            witness["derived_premises"] = [
                {"fact": atom, "proof": proof} for atom in witness["body"]
                if (proof := provenance.get((witness["scene"], atom["predicate"], tuple(atom["args"]))))
            ]
    for entry in report["learned_rules"]:
        prior_rules.setdefault(entry["pattern"]["id"], entry)
    report["active_for_candidate_expansion"] = [entry["pattern"]["id"] for entry in active] if feedback else []
    report["derived_observation_count"] = len(provenance)
    report["masked"] = sorted(mask)
    return report, list(prior_rules.values())


def run_conditions(raw, verifier):
    first, learned = tick(raw, verifier, [])
    assert len(learned) == 1
    first_id = learned[0]["pattern"]["id"]

    def branch(masks, feedback=True, starting=None):
        rounds = [first]
        knowledge = learned if starting is None else starting
        for mask in masks:
            report, knowledge = tick(raw, verifier, knowledge, mask=mask, feedback=feedback)
            rounds.append(report)
        active = [entry for entry in knowledge if entry["pattern"]["id"] not in masks[-1]]
        return {"rounds": rounds, "stored_rules": knowledge, "active_rules": active}

    control = {
        "recursive": branch(((), ())),
        "fixed_view": branch(((), ()), feedback=False),
        "without_first_rule": branch(((first_id,), (first_id,))),
    }
    # The mask suppresses use without deleting knowledge. Remove it and replay
    # from the stored state produced by the blocked run.
    control["restored_first_rule"] = branch(((), ()), starting=control["without_first_rule"]["stored_rules"])
    assert control["recursive"] == control["restored_first_rule"]
    second = control["recursive"]["rounds"][1]["learned_rules"]
    new = [entry["pattern"]["id"] for entry in second if entry["pattern"]["id"] != first_id]
    if new:
        assert len(new) == 1
        control["without_second_rule"] = branch(((), (new[0],)))
    return control


def rule_id(hypotheses, family):
    rows = []
    for entry in hypotheses:
        pattern = entry["pattern"]
        if pattern["head"][0] != family[2][0]:
            continue
        if sorted(name for name, _ in pattern["body"]) == sorted(atom[0] for atom in family[:2]):
            rows.append(pattern["id"])
    assert len(rows) <= 1
    return rows[0] if rows else None


def audit_trial(control, targets, validation):
    first, second, third = targets["families"]
    actual = control["recursive"]["rounds"]
    r1 = rule_id(actual[0]["hypotheses"], first)
    r2 = rule_id(actual[1]["hypotheses"], second)
    assert r1 and r2 and not rule_id(actual[0]["hypotheses"], second)
    assert not rule_id(actual[1]["hypotheses"], third)
    r3 = rule_id(actual[2]["hypotheses"], third)
    assert bool(r3) != targets["negative_second_rule"]
    for label in ("fixed_view", "without_first_rule"):
        assert all(not rule_id(round["hypotheses"], second) and not rule_id(round["hypotheses"], third)
                   for round in control[label]["rounds"])
    if r3:
        removed = control["without_second_rule"]["rounds"]
        assert rule_id(removed[1]["hypotheses"], second) == r2
        assert not rule_id(removed[2]["hypotheses"], third)

    def evidence_link(report, target, required, earlier):
        item = next(row for row in report["hypotheses"] if row["pattern"]["id"] == target)
        premises = [premise for witness in item["discovery"] for premise in witness["derived_premises"]]
        assert premises
        assert all(required in {step.get("rule") for step in row["proof"]} for row in premises)
        worlds = {scene["id"]: scene["facts"] for scene in validation}
        verified = [proof for decision in item["validation"].values() for proof in decision["evidence"]]
        assert verified
        for proof in verified:
            facts = {tuple(row) for row in worlds[proof["scene"]]}
            for predicate, terms in item["pattern"]["body"]:
                assert (predicate, *(proof["binding"][var] for var in terms)) in facts
            assert not {family[0] for family in earlier[:2]}.issubset({row[0] for row in facts})
            assert proof["head_truth"] == (tuple(proof["conclusion"]) in facts)
        return {"id": target, "discovery_depends_on": required, "dependent_premises": len(premises),
                "status": item["status"], "independent_evidence": len(verified),
                "refuting_evidence": sum(row["head_truth"] is False for row in verified)}

    second_link = evidence_link(actual[1], r2, r1, first)
    if r3:
        third_link = evidence_link(actual[2], r3, r2, second)
        assert second_link["status"] == third_link["status"] == "verified"
    else:
        third_link = None
        assert second_link["status"] == "refuted" and second_link["refuting_evidence"]
    return {"first_rule": r1, "second_link": second_link, "third_link": third_link,
            "restoration_exact": control["recursive"] == control["restored_first_rule"]}


def run(output):
    if (output / "traces.json").exists():
        raise ValueError("existing_experiment")
    protocol = read(output / "protocol.json")
    assert all(sha(ROOT / name) == sha(output / "sources" / name) == digest
               for name, digest in protocol["sources_sha256"].items())
    assert all(sha(output / name) == digest for name, digest in protocol["inputs_sha256"].items())
    assert sha(PRIOR / "result.json") == protocol["previous_experiment_sha256"]
    discovery = read(output / "discovery.json")
    validation = read(output / "verification.private.json")
    trials = {key: run_conditions(observations_from(rows), Verifier(validation[key]))
              for key, rows in discovery.items()}
    write(output / "traces.json", trials)
    frozen = sha(output / "traces.json")
    transfer = read(output / "transfer.private.json")
    targets = read(output / "targets.private.json")
    scored = {}
    for key, control in trials.items():
        seed = key.rsplit(".", 1)[0]
        assert discovery[seed + ".0"] == discovery[seed + ".1"]
        audit = audit_trial(control, targets[key], validation[key])
        outcomes = {}
        for label, state in control.items():
            rows = [evaluate_case(case, state["active_rules"]) for case in transfer[key]]
            for case, row in zip(transfer[key], rows, strict=True):
                depth = case["depth"]
                expected = label != "without_first_rule" and (
                    depth == 1 or case["head_true"] and label in ("recursive", "restored_first_rule"))
                assert row["with_learned_rules"]["supported"] == expected and not row["rule_ablation"]["supported"], (
                    key, label, depth, row)
            outcomes[label] = rows
        scored[key] = {"audit": audit, "outcomes": outcomes}
    assert sha(output / "traces.json") == frozen
    assert all(sha(ROOT / name) == digest for name, digest in protocol["sources_sha256"].items())
    write(output / "transfer-results.json", scored)
    positives = [score for key, score in scored.items() if key.endswith(".0")]
    negatives = [score for key, score in scored.items() if key.endswith(".1")]
    result = {
        "positive_worlds": len(positives), "independent_counterexample_worlds": len(negatives),
        "candidate_R2_removed_and_restored": sum(row["audit"]["restoration_exact"] for row in positives),
        "candidate_R3_depends_on_R2": sum(bool(row["audit"]["third_link"]) for row in positives),
        "R2_refuted_by_independent_evidence": sum(row["audit"]["second_link"]["status"] == "refuted" for row in negatives),
        "deepest_unseen_proofs": sum(row["with_learned_rules"]["supported"] for score in positives
                                   for row in score["outcomes"]["recursive"][-2:]),
        "deepest_unseen_proofs_fixed_view": sum(row["with_learned_rules"]["supported"] for score in positives
                                              for row in score["outcomes"]["fixed_view"][-2:]),
        "trace_frozen_before_scoring_sha256": frozen, "fixed_kernel": True,
        "tested_boundary": "三层、三种论元连接结构，每条规则最多两个前提；合成场景；本地复现。",
    }
    write(output / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("freeze", "run"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.operation == "freeze":
        freeze(args.output)
    else:
        print(run(args.output))
