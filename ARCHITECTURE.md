# Architecture

Dianoia names the research architecture; Caddie is the experimental student. This is a conceptual description of the existing research implementations, not a claim that all layers have been unified in a production system.

```text
Natural-language symbols
  ↓ learned token and construction interpretation
Scoped facts, entities, variables, relations, quantities
  ↓ binding, evidence checks and learned rule evaluation
Derived relations or unresolved constraints
  ↓ learned vocabulary and language realization
Answer / clarification / stated uncertainty

Teaching and evidence → reviewed knowledge
Existing knowledge → bounded inquiry → candidate facts or rules → review
```

## Fixed mechanisms versus learnable content

| Relatively stable mechanisms | Learnable content |
|---|---|
| Typed token representation and grammar evaluation | Words, senses, grammatical constructions |
| Variable binding and relational joins | Entities, attributes, predicates and facts |
| Rule interpretation | Scoped variable rules, exceptions, applicability |
| Evidence checking and teacher review boundary | Observations, corrections, independently supported knowledge |
| Bounded candidate exploration | New hypotheses and verified cognitive structures |

The relational kernel is a finite evidence-backed predicate and rule evaluator, with explicit scopes and contradiction handling. The archived rule experiments use a bounded one-/two-premise search prior, up to three shared variables. They do not establish unbounded program induction.

### Elementary relationship examples

```text
IsA(A, B) ∧ IsA(B, C) → IsA(A, C)
Read(X, home) ∧ Own(X, book, N) → bind X and N
```

The first is a transitivity rule in the stated classification scope; the second illustrates a conjunction with shared variables, not a universal statement about ownership.

A single category relation is not sufficient to conclude that two subclasses are disjoint. The classroom quantity solver additionally needs compatible counting bases and evidence for distinct described groups. Overlap, missing quantities, unresolved reference, and conflicting evidence must not be substituted with zero.

## Implementations represented here

- [E001-B evidence](experiments/E001-B/): actual classroom data, teacher feedback, learned rule descriptions and evaluation traces. The observed language parser remains limited to learned constructions; the preview does not contain the entire runtime.
- [E002 frozen source](experiments/E002/frozen-source/): deterministic, knowledge-grounded inquiry with a separate evidence verifier.
- [E003 frozen source](experiments/E003/frozen-source/): scoped relation solver, candidate rule induction and recursive study code. A transparent, small file-I/O adapter makes the archived studies portable without importing the full classroom.

Ordinary calculations and relation closures are deterministic. The classroom teacher may be a human or an external assistant supplying reviewed knowledge during instruction; the student is not a large-language-model answer generator.
