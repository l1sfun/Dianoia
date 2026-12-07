# E002 — Goal-free Knowledge-Seeking

**Research question:** Can knowledge-grounded exploration occur without an external, specific learning objective?

The frozen synthetic study on 3 December used initial typed symbols, observed facts, an external evidence verifier, and a computational budget. It supplied no task-specific objective, new user input, reward, or preferred predicate to the learner.

The archive records 192 episodes across study conditions, including 16 representative recursive-growth episodes with causal ablation confirmation. Those representative episodes recorded 361 newly verified facts and 303 recursive growth steps; no wrong fact writes were recorded in the archived batch. Sparse and absent evidence cases, waiting, and non-growth are retained.

See [completion and qualifications](../../experiments/E002/archive/completion.json), [protocol](../../experiments/E002/archive/manifest.json), [causal example](../../experiments/E002/archive/causal-example.json), and [episode traces](../../experiments/E002/archive/episodes.jsonl).

The evidence supports goal-free behavior within the engineered synthetic mechanism, not intrinsic subjective motivation, unbounded open-world exploration, or guaranteed efficient knowledge acquisition. Reproduction instructions are in [Experiments](../../experiments/README.md).
