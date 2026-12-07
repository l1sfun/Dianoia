import unittest

from deferred_relations import SourceSpan
from symbolic_relations import Atom, Fact, Rule, SymbolicRelations, Var


X, Y, Z, N = (Var(name) for name in ("X", "Y", "Z", "N"))


def atom(name, *terms):
    return Atom(name, terms)


def fact(name, *terms, scope="narration", asserted=True, text=None):
    return Fact(atom(name, *terms), scope, (SourceSpan(0, text or name),), asserted)


class SymbolicRelationTests(unittest.TestCase):
    read_at_home = atom("Read", X, "家")
    owns_books = atom("Own", X, "书", N)

    def test_original_example_joins_by_person_without_arithmetic(self):
        facts = [
            fact("Read", "爷爷", "家", text="爷爷在家读书"),
            fact("Read", "奶奶", "书店"),
            fact("Own", "爷爷", "书", 12, text="爷爷有12本书"),
            fact("Own", "奶奶", "书", 7),
        ]
        query = [self.read_at_home, self.owns_books]
        result = SymbolicRelations(facts).solve(query, [N], scope="narration", unique=[X])
        reverse = SymbolicRelations(reversed(facts)).solve(reversed(query), [N], scope="narration", unique=[X])
        self.assertEqual(result["status"], "understood")
        self.assertEqual(result["solutions"][0]["bindings"], {"X": "爷爷", "N": 12})
        self.assertEqual(result["solutions"][0]["bindings"], reverse["solutions"][0]["bindings"])
        self.assertEqual({step["evidence"][0]["text"] for step in result["solutions"][0]["proof"]},
                         {"爷爷在家读书", "爷爷有12本书"})

    def test_unrelated_predicates_use_the_same_join(self):
        store = SymbolicRelations([
            fact("IsA", "鲤鱼", "鱼"), fact("Location", "鲤鱼", "池塘"),
            fact("IsA", "麻雀", "鸟"), fact("Location", "麻雀", "树上"),
        ])
        result = store.solve([atom("IsA", X, "鱼"), atom("Location", X, Y)], [Y], scope="narration")
        self.assertEqual(result["solutions"][0]["bindings"], {"Y": "池塘"})

    def test_shared_variable_excludes_unrelated_quantity(self):
        store = SymbolicRelations([fact("Read", "爷爷", "家"), fact("Own", "奶奶", "书", 7)])
        query = [self.read_at_home, self.owns_books]
        self.assertEqual(store.solve(query, [N], scope="narration", closed=False)["status"], "pending")
        self.assertEqual(store.solve(query, [N], scope="narration")["status"], "insufficient_evidence")

    def test_singular_referent_remains_ambiguous_when_both_values_agree(self):
        store = SymbolicRelations([
            fact("Read", "爷爷", "家"), fact("Read", "奶奶", "家"),
            fact("Own", "爷爷", "书", 12), fact("Own", "奶奶", "书", 12),
        ])
        query = [self.read_at_home, self.owns_books]
        result = store.solve(query, [N], scope="narration", unique=[X])
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual({row["bindings"]["X"] for row in result["solutions"]}, {"爷爷", "奶奶"})
        self.assertEqual(store.solve(query, [N], scope="narration")["status"], "understood")

    def test_quote_and_narration_do_not_bind_across_scopes(self):
        store = SymbolicRelations([
            fact("Read", "爷爷", "家"), fact("Own", "爷爷", "书", 12, scope="quote:爷爷"),
        ])
        result = store.solve([self.read_at_home, self.owns_books], [N], scope="narration")
        self.assertEqual(result["status"], "insufficient_evidence")
        quote = store.solve([self.owns_books], [N], scope="quote:爷爷")
        self.assertEqual(quote["solutions"][0]["bindings"], {"N": 12})

    def test_declared_transitivity_and_rule_ablation(self):
        rule = Rule("greater.transitive", atom("Greater", X, Z), (atom("Greater", X, Y), atom("Greater", Y, Z)))
        facts = [fact("Greater", "甲", "乙"), fact("Greater", "乙", "丙"),
                 fact("Cause", "事件甲", "事件乙"), fact("Cause", "事件乙", "事件丙")]
        query = [atom("Greater", X, "丙"), atom("Greater", X, "乙")]
        result = SymbolicRelations(facts, [rule]).solve(query, [X], scope="narration")
        self.assertEqual(result["solutions"][0]["bindings"], {"X": "甲"})
        self.assertTrue(any(step.get("rule") == rule.name for step in result["solutions"][0]["proof"]))
        self.assertEqual(SymbolicRelations(facts).solve(query, [X], scope="narration")["status"], "insufficient_evidence")
        events = [atom("Cause", X, "事件乙"), atom("Cause", X, "事件丙")]
        self.assertEqual(SymbolicRelations(facts, [rule]).solve(events, [X], scope="narration")["status"],
                         "insufficient_evidence")

    def test_contradiction_has_both_sources(self):
        store = SymbolicRelations([
            fact("Read", "爷爷", "家", text="爷爷在家读书"),
            fact("Read", "爷爷", "家", asserted=False, text="爷爷没有在家读书"),
            fact("Own", "爷爷", "书", 12),
        ])
        result = store.solve([self.read_at_home, self.owns_books], [N], scope="narration")
        self.assertEqual(result["reason"], "conflicting_evidence")
        self.assertEqual(result["conflicts"][0]["contradiction"][0]["text"], "爷爷没有在家读书")

    def test_relation_symbols_can_be_arguments(self):
        result = SymbolicRelations([fact("HasProperty", "Greater", "transitive")]).solve(
            [atom("HasProperty", X, "transitive")], [X], scope="narration")
        self.assertEqual(result["solutions"][0]["bindings"], {"X": "Greater"})

    def test_unsafe_rule_and_incomplete_budget(self):
        with self.assertRaisesRegex(ValueError, "rule_requires_bound_head"):
            Rule("unsafe", atom("Own", X, "书", N), (atom("Read", X, "家"),))
        store = SymbolicRelations([fact("Read", "爷爷", "家"), fact("Own", "爷爷", "书", 12)])
        result = store.solve([self.read_at_home, self.owns_books], [N], scope="narration", budget=1)
        self.assertEqual(result["reason"], "relation_budget")
