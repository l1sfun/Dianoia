"""Bounded symbolic inquiry, independent of reply generation and external tools.

Knowledge is a read-only view of learned symbols, relations and quantified rules.
Only an application-owned verifier can supply evidence, and only an existing
knowledge updater can commit a change. A scene is a target, never evidence.
"""
import copy
import hashlib
import json


VERSION = 'curiosity-0.2'
MAX_BUDGET = 16
MAX_PENDING = 256
WORLD_EVIDENCE = {'observation', 'curated_source', 'user_report'}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        allow_nan=False).encode()).hexdigest()


def relation_key(value):
    result = {k: copy.deepcopy(value.get(k, {} if k == 'scope' else None))
        for k in ('subject', 'predicate', 'scope')}
    if 'object' in value:
        result['object'] = copy.deepcopy(value['object'])
    return result


def _matches_relation(result, target):
    actual, expected = relation_key(result), relation_key(target)
    if target.get('query') == 'object':
        if 'object' not in actual:
            return False
        actual.pop('object')
    return actual == expected


def lookup_relation(knowledge, target):
    """Absence and conflicting evidence both remain explicit; no closed world."""
    matches = [r for r in knowledge.get('relations', [])
        if _matches_relation(r, target) and _world_evidence(r, target)]
    values = {r['polarity'] for r in matches if type(r.get('polarity')) is bool}
    return ('conflict' if len(values) > 1 else 'supported' if True in values
        else 'refuted' if False in values else 'unknown')


def _world_evidence(result, target):
    if type(result.get('polarity')) is not bool:
        return False
    return any(isinstance(e, dict) and e.get('kind') in WORLD_EVIDENCE and e.get('source_id')
        and isinstance(e.get('claim'), dict)
        and (e['kind'] != 'user_report' or bool(target.get('scope', {}).get('WHO')))
        and _matches_relation(result, target)
        and relation_key(e.get('claim', {})) == relation_key(result)
        and e['claim'].get('polarity') is result['polarity']
        for e in result.get('evidence', []))


def _frontier(knowledge, scene):
    symbols = knowledge.get('symbols', {})
    if scene:
        for target in scene.get('targets', []):
            if target.get('kind') in ('lexical_gap', 'syntax_gap', 'semantic_gap',
                    'language_application', 'relation'):
                yield copy.deepcopy(target)
    # No user task is needed: seek new objects for already known predicates.
    predicates = {}
    for item in [*knowledge.get('relations', []), *knowledge.get('rules', [])]:
        predicate = item.get('predicate')
        if predicate not in symbols:
            continue
        domain = symbols[predicate].get('domain')
        if domain:
            predicates[predicate] = domain
    for predicate, domain in sorted(predicates.items()):
        spec = symbols[predicate]
        # An optional learned relational domain restriction: an object becomes
        # available for inquiry only through an already evidenced referent.
        # No hidden environment edge or domain-specific traversal order is read.
        grounded = {}
        if spec.get('frontier') == 'grounded_referents':
            for fact in knowledge.get('relations', []):
                if fact.get('polarity') is not True or not _world_evidence(fact, fact):
                    continue
                for referent in (fact.get('subject'), fact.get('object')):
                    if referent in symbols:
                        grounded.setdefault(referent, []).append({'fact_id': fact.get('id', fingerprint(fact)),
                            'use': 'exposes_subject', 'referent': referent})
        for subject, entry in sorted(symbols.items()):
            if domain not in entry.get('types', []):
                continue
            if spec.get('frontier') == 'grounded_referents' and subject not in grounded:
                continue
            target = {'kind': 'relation', 'subject': subject,
                'predicate': predicate, 'scope': {}}
            if spec.get('object_domain'):
                target['query'] = 'object'
            if subject in grounded:
                target['basis'] = grounded[subject]
            if lookup_relation(knowledge, target) == 'unknown':
                yield target
    for target in knowledge.get('applications', []):
        yield copy.deepcopy(target)


def _deductions(knowledge, target):
    """A taught implication is usable only in its direction and exact scope."""
    types = knowledge.get('symbols', {}).get(target.get('subject'), {}).get('types', [])
    result = []
    for rule in knowledge.get('rules', []):
        if (rule.get('active', True) and rule.get('quantifier') == 'all'
                and rule.get('subject_type') in types
                and rule.get('predicate') == target.get('predicate')
                and rule.get('scope', {}) == target.get('scope', {})
                and type(rule.get('polarity')) is bool and rule.get('evidence')):
            result.append({'rule_id': rule['id'], 'polarity': rule['polarity'],
                'evidence': copy.deepcopy(rule['evidence'])})
    return result


def _counterexamples(knowledge, target, result):
    symbol = knowledge.get('symbols', {}).get(target['subject'], {})
    found = []
    for rule in knowledge.get('rules', []):
        if (not rule.get('active', True) or rule.get('predicate') != target['predicate']
                or rule.get('scope', {}) != target.get('scope', {})):
            continue
        quantifier = rule.get('quantifier')
        violation = (quantifier == 'all' and rule.get('subject_type') in symbol.get('types', [])
            and type(rule.get('polarity')) is bool and rule['polarity'] != result['polarity'])
        violation |= (quantifier == 'only' and result['polarity'] is True
            and rule.get('subject_type') in symbol.get('not_types', []))
        if violation:
            found.append({'kind': 'rule_revision', 'rule_id': rule['id'],
                'operation': 'retain_counterexample_for_review',
                'counterexample': {**relation_key(result), 'polarity': result['polarity']},
                'evidence': copy.deepcopy(result['evidence'])})
    return found


def curiosity_step(knowledge, scene=None, budget=1, *, state=None, verify=None,
                   update=None, learning_locked=False, enabled=True, cancelled=None,
                   candidate_limit=512):
    """Return hypotheses, structured questions and *actually committed* changes.

    ``verify(target)`` is an explicitly supplied local/evidence adapter. For a
    world relation it returns an exact claim, polarity, and sourced evidence;
    for language it returns a grammar proof, not evidence of a world event.
    ``update(change)`` must use the host's validated knowledge update path and
    return True on commit. No callback means no write or external acquisition.
    Pass session-owned ``state`` for deduplication. It is not factual knowledge.
    """
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError('curiosity_budget_must_be_0_to_16')
    if type(candidate_limit) is not int or not 0 <= candidate_limit <= 512:
        raise ValueError('candidate_limit_must_be_0_to_512')
    if state is None:
        state = {}
    report = {'version': VERSION, 'hypotheses': [], 'questions': [],
        'verified_applications': [], 'verified_changes': [], 'proposed_changes': [],
        'processed': 0, 'candidate_checks': 0, 'repeated_candidates': 0,
        'status': 'waiting', 'learning_locked': learning_locked,
        'evidence_adapter': 'host_verifier' if verify else 'none'}
    if not enabled or not budget or not candidate_limit or state.get('paused'):
        report['status'] = 'disabled' if not enabled else 'paused' if state.get('paused') else 'budget_exhausted'
        return report
    seen = state.setdefault('seen', {})
    revision = fingerprint({k: v for k, v in knowledge.items() if k != 'applications'})
    # Bound frontier traversal as well as reasoning; never scan indefinitely.
    for position, target in enumerate(_frontier(knowledge, scene)):
        if position >= candidate_limit or report['processed'] >= budget:
            break
        report['candidate_checks'] += 1
        if cancelled and cancelled():
            report['status'] = 'cancelled'
            break
        identity = fingerprint([revision, knowledge.get('evidence_revision', 0), target])
        if identity in seen:
            report['repeated_candidates'] += 1
            continue
        if len(seen) >= MAX_PENDING:
            report['status'] = 'state_limit'
            break
        kind = target.get('kind')
        if kind == 'relation':
            symbols = knowledge.get('symbols', {})
            if target.get('subject') not in symbols or target.get('predicate') not in symbols:
                continue
            known = lookup_relation(knowledge, target)
            if known in ('supported', 'refuted'):
                continue
        report['processed'] += 1
        hypothesis = {'id': identity, 'target': target, 'status': 'unverified',
            'basis': (_deductions(knowledge, target) + copy.deepcopy(target.get('basis', [])))
                if kind == 'relation' else copy.deepcopy(target.get('basis', [])),
            'world_fact': False}
        report['hypotheses'].append(hypothesis)
        question = {'hypothesis_id': identity, 'kind': kind,
            'target': copy.deepcopy(target), 'status': 'awaiting_evidence'}
        report['questions'].append(question)
        if cancelled and cancelled():
            report['status'] = 'cancelled'
            break
        result = None
        if verify is not None:
            try:
                result = verify(copy.deepcopy(target))
            except Exception:
                question['status'] = 'verifier_failed'
        if isinstance(result, dict) and kind == 'language_application':
            if (result.get('status') == 'valid_expression' and result.get('grammar_rules')
                    and result.get('text') == target.get('text')
                    and result.get('knowledge_revision') == knowledge.get('revision')
                    and set(result['grammar_rules']).issubset(knowledge.get('grammar_rule_ids', []))):
                hypothesis['status'] = question['status'] = 'verified_expression'
                report['verified_applications'].append({'target': target,
                    'proof': copy.deepcopy(result), 'world_fact': False})
        elif isinstance(result, dict) and kind == 'relation':
            object_type = knowledge.get('symbols', {}).get(target.get('predicate'), {}).get('object_domain')
            object_valid = (not object_type or (isinstance(result.get('object'), str)
                and object_type in knowledge.get('symbols', {}).get(result['object'], {}).get('types', [])))
            if object_valid and _matches_relation(result, target) and _world_evidence(result, target):
                changes = [{'kind': 'relation', **relation_key(result),
                    'polarity': result['polarity'], 'evidence': copy.deepcopy(result['evidence'])},
                    *_counterexamples(knowledge, target, result)]
                hypothesis['status'] = question['status'] = 'evidence_available'
                report['proposed_changes'].extend(copy.deepcopy(changes))
                if update is not None and not learning_locked:
                    for change in changes:
                        if cancelled and cancelled():
                            report['status'] = 'cancelled'
                            break
                        try:
                            committed = update(copy.deepcopy(change)) is True
                        except Exception:
                            committed = False
                        if committed:
                            report['verified_changes'].append(copy.deepcopy(change))
                        else:
                            question['status'] = 'update_not_committed'
                elif learning_locked:
                    question['status'] = 'learning_locked'
        if report['status'] == 'cancelled':
            break
        seen[identity] = {'target': copy.deepcopy(target), 'status': question['status']}
    if report['status'] == 'waiting' and report['processed']:
        report['status'] = 'budget_exhausted' if report['processed'] == budget else 'completed'
    report['tracked_count'] = len(seen)
    report['pending_count'] = sum(v['status'] not in ('verified_expression', 'evidence_available')
        for v in seen.values())
    return report
