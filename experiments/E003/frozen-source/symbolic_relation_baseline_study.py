"""Freeze and measure three separate Dianoia research baselines."""

import argparse
from collections import Counter
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

from curiosity import curiosity_step
from curiosity_recursive_study import BoundedWorld, infer, make_world
from deferred_relations import SourceSpan
from primary_training import ROOT, read, sha, write
from symbolic_relations import Atom, Fact, Rule, SymbolicRelations, Var
from textbook_grade1_deferred import spans
from textbook_grade1_natural import ask
from textbook_grade1_relations import LATEST, RelatedRoutes
from textbook_study import load_student


SOURCES = ("symbolic_relations.py", "deferred_relations.py", "tests/test_symbolic_relations.py",
           "symbolic_relation_baseline_study.py")
ABSTRACTION_CASES = [
    ("场景连接", "爷爷在家读书。奶奶在书店读书。爷爷有12本书，奶奶有7本书。", "在家读书的人有多少本书？",
     {"value": 12}),
    ("交换地点", "爷爷在书店读书。奶奶在家读书。爷爷有12本书，奶奶有7本书。", "在家读书的人有多少本书？",
     {"value": 7}),
    ("场景改写", "哥哥在公园读书。弟弟在学校读书。哥哥有8本书，弟弟有13本书。", "在学校读书的人有多少本书？",
     {"value": 13}),
    ("两个匹配人物", "爷爷在家读书。奶奶在家读书。爷爷有12本书，奶奶有7本书。", "在家读书的人有多少本书？",
     {"status": "ambiguous"}),
    ("地点问句对照", "弟弟在学校读书。哥哥在教室写字。", "弟弟在哪儿读书？", {"value": "学校"}),
    ("数量问句对照", "小夏有7本书。小汪有16本书。", "小汪比小夏多多少本书？", {"value": 9}),
]
SEEDS = (37, 73, 109, 151, 197, 241)


def atom(name, *args):
    return Atom(name, args)


def proposition(name, *args, evidence, scope="narration"):
    return Fact(atom(name, *args), scope, (SourceSpan(0, evidence),))


def composition(output):
    path = output / "sources" / "tests/test_symbolic_relations.py"
    spec = importlib.util.spec_from_file_location("frozen_symbolic_relation_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    results = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromModule(module).run(results)
    assert results.wasSuccessful() and results.testsRun == 9
    x, y, z, amount = (Var(name) for name in ("X", "Y", "Z", "N"))
    stocks = [
        proposition("Read", "爷爷", "家", evidence="爷爷在家读书"),
        proposition("Read", "奶奶", "书店", evidence="奶奶在书店读书"),
        proposition("Own", "爷爷", "书", 12, evidence="爷爷有12本书"),
        proposition("Own", "奶奶", "书", 7, evidence="奶奶有7本书"),
    ]
    joined = SymbolicRelations(stocks).solve(
        [atom("Read", x, "家"), atom("Own", x, "书", amount)], [amount], unique=[x], scope="narration")
    assert joined["solutions"][0]["bindings"] == {"X": "爷爷", "N": 12}
    edges = [proposition("Greater", "舟", "石", evidence="舟大于石"),
             proposition("Greater", "石", "瓦", evidence="石大于瓦")]
    transitive = Rule("greater.transitive", atom("Greater", x, z), (atom("Greater", x, y), atom("Greater", y, z)))
    query = [atom("Greater", x, "瓦"), atom("Greater", x, "石")]
    present = SymbolicRelations(edges, [transitive]).solve(query, [x], scope="narration")
    absent = SymbolicRelations(edges).solve(query, [x], scope="narration")
    assert present["solutions"][0]["bindings"] == {"X": "舟"} and absent["status"] == "insufficient_evidence"
    return {
        "status": "preliminary_supported", "unit_checks": {"passed": results.testsRun, "total": results.testsRun},
        "input": "结构化、带来源的事实及声明式查询",
        "shared_variable_join": joined,
        "declared_rule_ablation": {"same_observations": True, "rule": transitive.name,
                                   "with_rule": present, "without_rule": absent},
        "scope_limits": [
            "只对指定作用域求解。作用域标签与论元的来源由调用方提供。",
            "约束当前由共享变量、常量和有限关系规则表达。",
            "规则由调用方声明，推理结果与观察证据一起返回。",
            "唯一性按完整匹配的变量投影判断。如需先确认特指对象唯一，须单独验证描述的候选集。",
        ],
    }


def abstraction():
    student = load_student(LATEST)
    knowledge = student.knowledge_hash
    engine = RelatedRoutes(student)
    rows = []
    with patch.object(SymbolicRelations, "solve", wraps=SymbolicRelations.solve) as called:
        for label, source, question, expected in ABSTRACTION_CASES:
            output = ask(engine, source + question)
            row = {"label": label, "source": source, "question": question, "expected": expected,
                   "observed": output, "passed": all(output.get(k) == v for k, v in expected.items())}
            rows.append(row)
        raw_kernel_calls = called.call_count
    assert raw_kernel_calls == 0 and student.knowledge_hash == knowledge and student.learning_locked
    component_facts = []
    for segment in spans(ABSTRACTION_CASES[0][1], "。，"):
        statement = engine.reader.frames(segment.text)
        quantity = engine.quantities.identify(segment.text)
        result = statement if statement["status"] == "understood" else quantity
        component_facts.append({"source": segment.record(), "existing_component": result})
    assert len(component_facts) == 4 and all(row["existing_component"]["status"] == "understood"
                                             for row in component_facts)
    return {
        "status": "unverified", "raw_cases": rows, "kernel_calls_from_raw_entry": raw_kernel_calls,
        "mixed_passed": sum(row["passed"] for row in rows[:4]), "mixed_total": 4,
        "single_domain_controls_passed": sum(row["passed"] for row in rows[4:]), "single_domain_controls_total": 2,
        "existing_component_outputs": component_facts, "checkpoint": knowledge,
        "validation_evidence_required": "原文自动产生可核对的关系、变量与作用域，跨改写保留语义，组合计算保留来源。",
    }


def rule_inquiry():
    episodes = []
    for seed in SEEDS:
        initial, hidden, _ = make_world(seed)
        prior, = initial["rules"]
        initial["rules"] = []
        first = next(iter(hidden))
        claim = {"subject": first, "predicate": "NEXT", "object": hidden[first], "scope": {}, "polarity": True}
        initial["relations"].append({**claim, "id": "initial.edge",
                                     "evidence": [{"kind": "observation", "source_id": "initial-edge", "claim": claim}]})
        verifier = BoundedWorld(hidden, quota=8)
        reports, tracker, learned = [], {}, []

        def accept_fact(change):
            if change["kind"] != "relation":
                return False
            learned.append(deepcopy(change))
            initial["relations"].append({**change, "id": f"observed.{len(learned)}"})
            initial["revision"] += 1
            return True

        for _ in range(8):
            if len(verifier.calls) >= verifier.quota:
                break
            report = curiosity_step(initial, scene=None, verify=verifier.verify, update=accept_fact, state=tracker)
            reports.append(report)
            if report["status"] == "waiting":
                break
        assert not initial["rules"]
        assert all((fact["subject"], fact["object"]) in hidden.items() for fact in learned)
        second = hidden[first]
        probe = {"subject": first, "predicate": "REACHES", "object": hidden[second], "scope": {}}
        with_rule = {**initial, "rules": [prior]}
        absent, declared = infer(initial, probe), infer(with_rule, probe)
        assert absent == "unknown" and declared == "supported"
        episodes.append({"seed": seed, "learned_facts": learned, "reports": reports,
                         "hypothesis_kinds": dict(Counter(h["target"]["kind"] for report in reports for h in report["hypotheses"])),
                         "proposed_kinds": dict(Counter(c["kind"] for report in reports for c in report["proposed_changes"])),
                         "rule_count_after": len(initial["rules"]), "probe": probe,
                         "same_facts_control": {"without_rule": absent, "with_declared_rule": declared}})
    return {
        "status": "unverified", "episodes": episodes, "verified_new_facts": sum(len(e["learned_facts"]) for e in episodes),
        "new_rule_candidates": sum(e["hypothesis_kinds"].get("rule", 0) for e in episodes),
        "new_rules_learned": sum(e["rule_count_after"] for e in episodes),
        "existing_mechanism": "现有求知前沿提出具体关系事实和语言应用，也可为已有规则留下反例。",
        "validation_evidence_required": "不提供目标规则，从观察自主产生规则候选；由独立世界验证和反例筛选；固定事实消融规则后，迁移能力随规则变化。",
    }


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    sources = {filename: sha(ROOT / filename) for filename in SOURCES}
    for filename in SOURCES:
        target = output / "sources" / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / filename).read_bytes())
    dependencies = {str(path.relative_to(ROOT)): sha(path) for path in (
        ROOT / "curiosity.py", ROOT / "curiosity_recursive_study.py", ROOT / "textbook_grade1_natural.py",
        LATEST / "student.checkpoint.json", LATEST / "manifest.json")}
    write(output / "manifest.json", {"name": "Dianoia 三命题基线", "sources_sha256": sources,
                                    "dependency_sha256": dependencies, "rule_inquiry_seeds": SEEDS,
                                    "abstraction_inputs": ABSTRACTION_CASES})
    checks = {}
    for key, operation in (("composition", lambda: composition(output)),
                           ("abstraction", abstraction), ("rule-inquiry", rule_inquiry)):
        result = operation()
        filename = f"{key}.json"
        write(output / filename, result)
        checks[key] = {"status": result["status"], "record": filename}
    assert all(sha(ROOT / filename) == sha(output / "sources" / filename) == digest
               for filename, digest in sources.items())
    assert all(sha(ROOT / filename) == digest for filename, digest in dependencies.items())
    write(output / "result.json", {"checks": checks, "frozen_source_verified": True})
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(run(parser.parse_args().output))
