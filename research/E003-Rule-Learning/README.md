# E003 — Rule Learning and Recursive Rule Inquiry

**Research question:** Can rules themselves become knowledge, and can acquiring a rule expand what the learner can next investigate?

Two distinct synthetic studies are preserved.

1. [Initial rule-inquiry result](../../experiments/E003/archive/initial-rule-inquiry/result.json): 32 worlds under transitive, nontransitive, contextual and evidence-insufficient conditions; 128 probe pairs. The transitive environments supported 32/32 target probes, the contextual environments supported 16/32; false-supported counts were zero in the archived conditions. Unsupported positive probes in the insufficient-evidence condition were withheld rather than guessed. The study used bounded one-/two-premise candidates with shared variables.
2. [Recursive rule-inquiry result](../../experiments/E003/archive/rule-recursion/result.json): six positive worlds and six independent counterexample worlds. In all six positive worlds, removing/restoring the first learned rule removed/restored subsequent candidate availability, and the third candidate depended on the second rule. Independent counterexamples refuted the second rule in the six negative worlds. The recursive condition supported 12 deepest unseen proofs versus zero in the fixed initial-view control.

A [local independent computation audit](../../experiments/E003/archive/rule-recursion/independent-check.json) recomputed 162 round traces and 324 transfer checks in the same workspace using separately implemented checks. It was not an external research-group replication.

The [causal example](../../experiments/E003/archive/rule-recursion/causal-example.json) documents the chain and ablation. The frozen study-source files are included with a small portable I/O adapter; [experiment instructions](../../experiments/README.md) describe a fresh local replay.

**Scope:** finite synthetic environments, three tested rule layers, three variable-link structures, no more than two premises per rule. This is a proof of concept, not a claim of arbitrary rule discovery from open natural language.
