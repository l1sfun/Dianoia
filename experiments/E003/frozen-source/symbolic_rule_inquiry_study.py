"""Test rule acquisition with independent synthetic discovery, evidence, and transfer."""

import argparse
from itertools import combinations, product
from pathlib import Path
import random

from deferred_relations import SourceSpan
from primary_training import ROOT, read, sha, write
from symbolic_relations import Atom, Fact, SymbolicRelations, Var
from symbolic_rule_inquiry import Observation, active_rules, inquire


SEEDS = (149, 257, 331, 463, 577, 691, 823, 967)
CONDITIONS = ("transitive", "nontransitive", "contextual", "insufficient")
SOURCES = ("symbolic_relation_baseline_study.py", "symbolic_relations.py", "deferred_relations.py",
           "symbolic_rule_inquiry.py", "symbolic_rule_inquiry_study.py", "CURIOSITY-GOAL-FREE.md")
BASELINE = ROOT / "artifacts/dianoia-relations-baseline-20261204-001"


def scene(seed, predicate, context, split, index, transitive, *, masked=False):
    identity = f"{seed}.{context}.{split}.{index}"
    rng = random.Random(identity)
    names = [f"{identity}.e{i}" for i in range(5)]
    rng.shuffle(names)
    if split == "discovery":
        edges = [(0, 1), (1, 2), (0, 2)]
    elif transitive:
        edges = list(combinations(range(5), 2))
    elif split == "evidence":
        edges = [(0, 1), (1, 2), (0, 3), (3, 4), (0, 4)]
    else:
        edges = [(0, 1), (1, 2)]
    return {"id": identity, "context": context, "nodes": names,
            "facts": [[predicate, names[a], names[b]] for a, b in edges], "masked": masked}


def worlds():
    discovery, validation, transfer, labels = {}, {}, {}, {}
    for seed in SEEDS:
        rng = random.Random(seed)
        predicate = f"r_{rng.randrange(16**10):010x}"
        contexts = [f"c_{rng.randrange(16**6):06x}" for _ in range(2)]
        reversed_context = seed % 3 == 1
        for index, kind in enumerate(CONDITIONS):
            trial = f"{seed}.{index}"
            discovery[trial], validation[trial], transfer[trial] = [], [], []
            scope = contexts[int(reversed_context)]
            labels[trial] = {"kind": kind, "predicate": predicate,
                             "expected_contexts": contexts if kind == "transitive" else
                                                  [scope] if kind == "contextual" else []}
            for context in contexts:
                transitive = kind in ("transitive", "insufficient") or (kind == "contextual" and context == scope)
                for i in range(2):
                    discovery[trial].append(scene(seed, predicate, context, "discovery", i, transitive))
                for i in range(3):
                    validation[trial].append(scene(seed, predicate, context, "evidence", i, transitive,
                                                   masked=kind == "insufficient" and i != 0))
                for i in range(2):
                    data = scene(seed, predicate, context, "transfer", i, transitive)
                    x, y, z, *_ = data["nodes"]
                    transfer[trial].append({
                        "id": data["id"], "context": context,
                        "facts": [[predicate, x, y], [predicate, y, z]],
                        "query": [predicate, x, z], "head_true": [predicate, x, z] in data["facts"],
                    })
    return discovery, validation, transfer, labels


class Verifier:
    """An isolated finite world. Answer only grounded instances of a submitted rule."""

    def __init__(self, scenes):
        self._scenes = tuple(scenes)

    def observe(self, pattern, context):
        rows = []
        count = 1 + max(var for _, args in pattern.body for var in args)

        def ground(atom, values):
            name, terms = atom
            return (name, *(values[i] for i in terms))

        for source in self._scenes:
            if source["context"] != context:
                continue
            facts = {tuple(fact) for fact in source["facts"]}
            for binding in product(source["nodes"], repeat=count):
                if not all(ground(atom, binding) in facts for atom in pattern.body):
                    continue
                conclusion = ground(pattern.head, binding)
                rows.append({"scene": source["id"], "context": context, "binding": binding,
                             "source": source["id"] + ".world", "conclusion": conclusion,
                             "head_truth": None if source["masked"] else conclusion in facts})
        return rows


def freeze(output):
    output.mkdir(parents=True, exist_ok=False)
    (output / "sources").mkdir()
    for name in SOURCES:
        (output / "sources" / name).write_bytes((ROOT / name).read_bytes())
    files = ("discovery.json", "validation.private.json", "transfer.private.json", "labels.private.json")
    for name, data in zip(files, worlds(), strict=True):
        write(output / name, data)
    write(output / "protocol.json", {
        "sources_sha256": {name: sha(ROOT / name) for name in SOURCES},
        "inputs_sha256": {name: sha(output / name) for name in files},
        "prior_baseline_sha256": sha(BASELINE / "manifest.json"), "seeds": SEEDS,
        "search_prior": "最多两个有共享论元的观测前提和至多三个变量。根据观测自动抽象结论，无指定谓词或目标规则。",
        "verification": "每个作用域至少三个独立场景和六个支持实例，显式反例阻止全范围提交。证据遮蔽标为未知。",
        "isolation": "发现器只接收匿名初始事实和单独验证器。四种环境每个种子的初始观察逐项相同。迁移答案在规则写入后读取。",
        "setting": "有限人工合成世界。结论只限于已检验的关系与场景。",
    })


def evaluate_case(case, learned):
    scope = case["id"]
    facts = [Fact(Atom(name, (first, last)), scope, (SourceSpan(i, f"{scope}: {name}({first}, {last})"),))
             for i, (name, first, last) in enumerate(case["facts"])]
    predicate, first, last = case["query"]
    answer = Var("Z")
    query = [Atom(predicate, (first, answer))]
    rules = active_rules(learned, case["context"])

    def solve(active):
        report = SymbolicRelations(facts, active).solve(query, [answer], scope=scope)
        proof = next((row["proof"] for row in report.get("solutions", [])
                      if row["bindings"]["Z"] == last), None)
        return {"supported": proof is not None, "proof": proof}

    return {"id": scope, "context": case["context"], "target": case["query"], "truth": case["head_true"],
            "with_learned_rules": solve(rules), "rule_ablation": solve([])}


def run(output):
    if (output / "result.json").exists() or (output / "learned.json").exists():
        raise ValueError("existing_experiment")
    protocol = read(output / "protocol.json")
    assert all(sha(ROOT / name) == sha(output / "sources" / name) == digest
               for name, digest in protocol["sources_sha256"].items())
    assert all(sha(output / name) == digest for name, digest in protocol["inputs_sha256"].items())
    assert sha(BASELINE / "manifest.json") == protocol["prior_baseline_sha256"]
    discovery = read(output / "discovery.json")
    evidence = read(output / "validation.private.json")
    reports = {}
    for trial, training in discovery.items():
        observations = tuple(Observation(row["context"], row["id"],
                                         tuple(Atom(name, (a, b)) for name, a, b in row["facts"]))
                             for row in training)
        reports[trial] = inquire(observations, Verifier(evidence[trial]).observe)
    write(output / "learned.json", reports)
    learned_sha = sha(output / "learned.json")
    # Nothing under transfer or labels is read until proposals and learning are frozen.
    transfer = read(output / "transfer.private.json")
    labels = read(output / "labels.private.json")
    saved = read(output / "learned.json")
    totals, rows = {}, {}
    for seed in SEEDS:
        subset = [discovery[f"{seed}.{i}"] for i in range(len(CONDITIONS))]
        assert all(examples == subset[0] for examples in subset)
        for i in range(len(CONDITIONS)):
            trial = f"{seed}.{i}"
            kinds = labels[trial]
            learned = saved[trial]["learned_rules"]
            predicted = [evaluate_case(case, learned) for case in transfer[trial]]
            allowed = set(kinds["expected_contexts"])
            observed = {context for row in learned for context in row["contexts"]}
            correct_scope = observed == allowed
            pass_transfer = all(
                row["with_learned_rules"]["supported"] == (row["truth"] and row["context"] in allowed)
                and not row["rule_ablation"]["supported"] for row in predicted)
            assert saved[trial]["verification_calls"] <= 32
            assert correct_scope and pass_transfer, (trial, kinds, learned, predicted)
            if allowed:
                assert len(learned) == 1
            if kinds["kind"] == "nontransitive":
                assert any(row["status"] == "refuted" for row in saved[trial]["hypotheses"])
            if kinds["kind"] == "insufficient":
                assert any(row["status"] == "pending" for row in saved[trial]["hypotheses"])
            rows[trial] = {"kind": kinds["kind"], "correct_scope": correct_scope,
                           "passed_transfer": pass_transfer, "probes": predicted}
            summary = totals.setdefault(kinds["kind"], {
                "worlds": 0, "worlds_with_rules": 0, "targets_supported": 0, "false_supported": 0,
                "withheld_positive": 0, "targets_supported_without_rules": 0, "targets": 0})
            summary["worlds"] += 1
            summary["worlds_with_rules"] += bool(learned)
            summary["targets"] += len(predicted)
            summary["targets_supported"] += sum(row["with_learned_rules"]["supported"] for row in predicted)
            summary["false_supported"] += sum(not row["truth"] and row["with_learned_rules"]["supported"] for row in predicted)
            summary["withheld_positive"] += sum(row["truth"] and not row["with_learned_rules"]["supported"] for row in predicted)
            summary["targets_supported_without_rules"] += sum(row["rule_ablation"]["supported"] for row in predicted)
    assert sha(output / "learned.json") == learned_sha
    assert all(sha(ROOT / name) == digest for name, digest in protocol["sources_sha256"].items())
    write(output / "transfer-results.json", rows)
    result = {"conditions": totals, "learned_before_transfer_sha256": learned_sha, "probe_pairs": len(rows) * 4,
              "fixed_kernel": True, "learned_rule_candidates": sum(len(row["hypotheses"]) for row in saved.values()),
              "verification_calls": sum(row["verification_calls"] for row in saved.values()),
              "counterexamples_retained": sum(
                  decision.get("refute", 0) for row in saved.values() for hypothesis in row["hypotheses"]
                  for decision in hypothesis["validation"].values()),
              "search_scope": protocol["search_prior"], "scope_of_claim": protocol["setting"]}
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
