# Dianoia — From Symbols to Cognition

**An Experimental Cognitive Architecture**  
**Research Preview · December 2026**

[中文说明](README.zh-CN.md) · [Philosophy](PHILOSOPHY.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [Research index](research/README.md) · [Experiments](experiments/README.md)

**12 December research update.** Caddie induced a same-batch quantity rule from two teacher demonstrations. It solved three controlled transfer items and kept four boundary cases unresolved. With a teacher restatement it solved Rui'an paper item 19. The original wording still produced a construction gap. [Study report](reports/E001-B-04-2026-12-12-zh.md) · [Evidence](experiments/E001-B/open-classroom-relation/evidence.json) · [Official website](https://l1sfun.com/dianoia/e001-b-04/)

Most contemporary AI systems acquire capabilities through large-scale parameter optimization. Dianoia explores a different question:

> Can cognitive capabilities emerge through the continuous acquisition, organization, and operation of symbols, relations, and rules?

Rather than beginning with a fully trained intelligence, Dianoia begins with an elementary cognitive architecture and investigates how its capabilities develop through education, knowledge-seeking, and feedback.

The objective is not merely to construct a system that possesses knowledge, but to investigate how a system can acquire knowledge, organize it, derive new knowledge, and eventually learn the rules by which knowledge itself is operated upon.

Dianoia is an ongoing experimental research project, **not an LLM-based agent framework, a claim of AGI, or a claim of artificial consciousness**. Caddie is the experimental symbolic student used in this research.

## The failure that changed the direction

On **3 December 2026**, an earlier frozen Caddie checkpoint attempted a publicly reproduced Zhejiang, Hangzhou Linping District Grade 3 final examination through a text interface.

| Subject | Trial score (100-point nominal scale) |
|---|---:|
| Chinese | **0 / 100** |
| Mathematics | **17.5 / 100** |

These were trial scores, not an official school administration. The reproduced paper omitted some diagrams, formatting, and item-level marking details. The numerical result is preserved with the original protocol and limitations in the [benchmark record](benchmarks/E001-2026-12-03-grade3-trial.json).

The lesson was not that Caddie needed more arithmetic functions. It was that identifying symbols and performing isolated operations did not establish the ability to build cognitive relations from natural language.

The project subsequently returned to the foundations of human education. A Grade 1 external-paper trial on 4 December yielded mathematics calculation **24/24** but word problems **0/26**. The model did not advance to Grade 2. See the [Grade 1 trial record](benchmarks/E001-B-2026-12-04-grade1-trial.json). The original scoring scope is retained; excluded questions are not silently awarded points.

## A continuous research programme

| Study | Research question | Current evidence |
|---|---|---|
| [E001 — Teaching](research/E001-Teaching/README.md) | Can symbolic knowledge and grammar be taught and reused? | Early controlled curriculum; external-paper failure exposes the difference between isolated operations and language understanding. |
| [E001-B — Basic Education](research/E001-B-Basic-Education/README.md) | Can human foundational education build reusable relations and support transfer? | Directly taught relation operations, guided ontology classification, new-object composition, and documented failures. |
| [E002 — Knowledge-Seeking](research/E002-Knowledge-Seeking/README.md) | Can knowledge-grounded exploration occur without an externally specified learning objective? | Recursive exploration and causal ablations in bounded synthetic environments. |
| [E003 — Rule Learning](research/E003-Rule-Learning/README.md) | Can new rules be learned, and can learned rules open later rule-discovery frontiers? | Bounded induction, independent counterexamples, three-layer recursive proof of concept, and a local independent computation audit. |
| Ontology self-organization | Can a system increasingly organize its own symbols and relationships? | Guided classification observed; broader self-organization remains a research direction. |

## Latest classroom evidence — 7 December 2026

| Observation | Recorded result |
|---|---:|
| Newly learned lexemes across five rounds | 126 (997 → 1123) |
| Concept facts and relations | 420 → 793 |
| Learner-proposed category relations approved by the teacher | 74 |
| Noun identification and category queries | 123/123 |
| Classroom application exercises | 47/52 |
| Follow-up natural-language expressions | **15/16** |
| Software regression suite | **805/805** |

The follow-up set includes appropriate unknown responses (3/3) as well as questions requiring a determinate result (12/13). It is a controlled internal evaluation, **not** a new external examination or an independent generalization benchmark. The 805 software tests measure engineering compatibility, not cognitive maturity. The early exam scores and the later internal results must not be plotted as scores on the same scale.

One example from the follow-up evaluation:

> 安安有5个茶壶，安安有3个保温杯，安安一共有多少个容器？  
> *An'an has five teapots and three insulated cups. How many containers are described?*

Caddie answered **8 containers**. The archived proof traces the subclass and disjoint-counting relationships and uses the existing arithmetic operation. A new object did not require a new question-specific solver.

Another example combines a height comparison with a quantity constraint using a shared subject variable. Not every composition works: the same style of total-count question for the higher-level term “fruit” failed at the language interface even though the fruit memberships and units had been taught.

Read the [full Chinese experimental report](reports/E001-B-2026-12-07-zh.md) and [recorded results](experiments/E001-B/symbol-samples/result.json). Failures, teacher corrections, and proof traces are included.

## What is available in this preview

- [Research history and claims](research/README.md)
- [Architecture and research boundaries](ARCHITECTURE.md)
- [Recorded benchmarks and scoring conditions](benchmarks/README.md)
- [Experiment evidence and reproduction instructions](experiments/README.md): frozen synthetic E002 and E003 study sources and a small relation-core unit-test suite.
- [Reports](reports/README.md), [changelog](CHANGELOG.md) and [roadmap](ROADMAP.md)

The preview intentionally does not distribute a running service, private teacher databases, credentials, unrelated workspace files, or third-party examination text. The selected classroom records are original fictional teaching examples. This is a research evidence release; a full standalone recreation of the complete Caddie classroom is not implied.

See [the experiment instructions](experiments/README.md) for local, standard-library Python reproduction. All reported historical claims refer to the archived experiment conditions.

## Research status

Dianoia does not claim a better general-purpose intelligence than an LLM. The current work uses limited symbol inventories, controlled constructions, explicit evidence environments, and bounded rule search. The purpose is to examine when knowledge changes **what a system can derive**, rather than only what it can recall.

The research is ongoing. Negative results and uncertainty are part of the evidence.
