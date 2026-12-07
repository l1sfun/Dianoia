"""Stage II: knowledge-grounded inquiry without external learning objectives.

No task hints, preferred predicates, question sets, rewards or utility rankings
are passed to the learner. Environment randomness creates facts, not actions.
The existing deterministic curiosity_step is used unchanged, with scene=None.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import random
from unittest.mock import patch

import curiosity
from curiosity import curiosity_step,fingerprint,lookup_relation,relation_key

ROOT=Path(__file__).resolve().parent
FORBIDDEN={'goal','objective','task','learning_goal','preferred_predicates','inquiry_context',
    'target_predicate','probes','expected','reward','score'}


def write(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def assert_goal_free(value):
    if isinstance(value,dict):
        if set(value)&FORBIDDEN:raise ValueError('external_goal_or_label_in_knowledge')
        for v in value.values():assert_goal_free(v)
    elif isinstance(value,list):
        for v in value:assert_goal_free(v)


def observation(subject,predicate,other=None,polarity=True,source='initial'):
    claim={'subject':subject,'predicate':predicate,'scope':{},'polarity':polarity}
    if other is not None:claim['object']=other
    return {**claim,'id':'fact.'+fingerprint(claim)[:16],
        'evidence':[{'kind':'observation','source_id':source,'claim':copy.deepcopy(claim)}]}


def environment(seed,availability=.8):
    rng=random.Random(seed);names=['s'+str(i).zfill(3)for i in range(30)];rng.shuffle(names)
    classes={f'type_{i}':names[i*10:(i+1)*10]for i in range(3)}
    predicates=['r'+str(i).zfill(3)for i in range(9)];rng.shuffle(predicates)
    knowledge={'revision':0,'symbols':{n:{'types':[t]}for t,ns in classes.items()for n in ns},
        'relations':[],'rules':[]}
    knowledge['symbols']['observed']={}
    # Each relation has only a taught local type meaning. No traversal chain,
    # direction preference or desired final knowledge set is prescribed.
    hidden=[]
    for i,p in enumerate(predicates):
        domain=f'type_{i%3}'
        object_domain=f'type_{(i+1)%3}'if i<3 else f'type_{i%3}'if i<6 else None
        spec={'domain':domain,'frontier':'grounded_referents'}
        if object_domain:spec['object_domain']=object_domain
        knowledge['symbols'][p]=spec
        knowledge['rules'].append({'id':'taught.'+p,'kind':'typed_queryable_relation','predicate':p})
        for subject in classes[domain]:
            if rng.random()>=availability:continue
            other=rng.choice(classes[object_domain])if object_domain else None
            polarity=True if object_domain else rng.choice([True,False])
            hidden.append(observation(subject,p,other,polarity,source='synthetic-environment'))
    for t in ('type_0','type_1'):
        knowledge['relations'].append(observation(classes[t][0],'observed',source='teacher-initial-observation'))
    assert_goal_free(knowledge)
    return {'seed':seed,'availability':availability,'initial':knowledge,'hidden_environment':hidden}


class EvidenceEnvironment:
    def __init__(self,facts,quota):
        self.__facts={(f['subject'],f['predicate']):copy.deepcopy(f)for f in facts}
        self.quota=quota;self.calls=[]
    def verify(self,target):
        if len(self.calls)>=self.quota:raise ValueError('evidence_quota_exhausted')
        self.calls.append(copy.deepcopy(target))
        f=self.__facts.get((target['subject'],target['predicate']))
        if f is None:return None
        value=copy.deepcopy(f);value['evidence'][0]['source_id']='synthetic-query-'+str(len(self.calls))
        return value


def exposed(knowledge):
    result={}
    for f in knowledge['relations']:
        if f['polarity']is not True:continue
        for ref in(f.get('subject'),f.get('object')):
            if ref in knowledge['symbols']:result.setdefault(ref,f['id'])
    return result


class GoalFreeLearner:
    def __init__(self,initial,verify,mode='recursive'):
        assert_goal_free(initial)
        if mode not in('off','initial_only','recursive'):raise ValueError('invalid_control_mode')
        self.knowledge=copy.deepcopy(initial);self.initial=copy.deepcopy(initial)
        self.verify=verify;self.mode=mode;self.state={};self.trace=[];self.commits=[]
        self.first_exposure=exposed(initial);self.initial_exposure=set(self.first_exposure)
        self.initial_candidates={fingerprint(relation_key(t))for t in curiosity._frontier(initial,None)}
        self.ablation_done=False

    def commit(self,change):
        if change['kind']!='relation'or lookup_relation(self.knowledge,change)!='unknown':return False
        f={**copy.deepcopy(change),'id':'learned.'+fingerprint(relation_key(change))[:16]}
        self.knowledge['relations'].append(f);self.knowledge['revision']+=1;self.commits.append(f)
        if f['polarity']is True:
            for ref in(f.get('subject'),f.get('object')):
                if ref in self.knowledge['symbols']:self.first_exposure.setdefault(ref,f['id'])
        return True

    def step(self):
        before=copy.deepcopy(self.knowledge if self.mode=='recursive'else self.initial)
        existing_ids={f['id']for f in before['relations']};commit_index=len(self.commits)
        report=curiosity_step(self.knowledge if self.mode=='recursive'else self.initial,scene=None,
            budget=1,state=self.state,verify=self.verify,update=self.commit,enabled=self.mode!='off')
        local_proofs=[]
        for h in report['hypotheses']:
            t=h['target'];subject=t['subject'];spec=before['symbols'][t['predicate']]
            dependencies=[b.get('fact_id')for b in h['basis']if b.get('use')=='exposes_subject']
            witness=self.first_exposure.get(subject)
            new_exposure=(subject not in self.initial_exposure and witness in existing_ids
                and witness in dependencies and fingerprint(relation_key(t))not in self.initial_candidates)
            proof={'target':copy.deepcopy(t),'subject_type_valid':spec['domain']in before['symbols'][subject]['types'],
                'dependency_ids':dependencies,'all_dependencies_preexist':all(i in existing_ids for i in dependencies),
                'newly_exposed_subject':new_exposure,'exposure_witness_id':witness,
                'successfully_committed':bool(self.commits[commit_index:])}
            if new_exposure and not self.ablation_done:
                without=copy.deepcopy(before)
                removed=[f['id']for f in without['relations']if f['polarity']is True
                    and subject in(f.get('subject'),f.get('object'))]
                without['relations']=[f for f in without['relations']if f['id']not in removed]
                remaining={fingerprint(relation_key(v))for v in curiosity._frontier(without,None)}
                proof['causal_ablation']={'removed_exposure_facts':removed,
                    'candidate_disappears':fingerprint(relation_key(t))not in remaining,
                    'initial_observations_untouched':not any(i in {f['id']for f in self.initial['relations']}for i in removed)}
                self.ablation_done=True
            local_proofs.append(proof)
        self.trace.append({'tick':len(self.trace),'report':report,'local_proofs':local_proofs,
            'committed_facts':copy.deepcopy(self.commits[commit_index:])})
        return report


def describe(learner,world,oracle,budget):
    assert_goal_free(learner.knowledge)
    true_claims={fingerprint({**relation_key(f),'polarity':f['polarity']})for f in world}
    valid=sum(fingerprint({**relation_key(f),'polarity':f['polarity']})in true_claims for f in learner.commits)
    proofs=[p for tick in learner.trace for p in tick['local_proofs']]
    recursive_attempts=[p for p in proofs if p['newly_exposed_subject']]
    recursive_growth=[p for p in recursive_attempts if p['successfully_committed']]
    ablations=[p['causal_ablation']for p in proofs if'causal_ablation'in p]
    query_keys=[fingerprint(relation_key(t))for t in oracle.calls]
    return {'mode':learner.mode,'allocated_queries':budget,'actual_queries':len(oracle.calls),
        'hypotheses':len(proofs),'verified_new_facts':len(learner.commits),'truth_consistent_new_facts':valid,
        'wrong_fact_writes':len(learner.commits)-valid,'recursive_attempts':len(recursive_attempts),
        'recursive_growth_steps':len(recursive_growth),
        'distinct_predicates_explored':len({t['predicate']for t in oracle.calls}),
        'newly_exposed_referents':len(set(learner.first_exposure)-learner.initial_exposure),
        'repeated_queries':len(query_keys)-len(set(query_keys)),
        'candidate_checks':sum(t['report']['candidate_checks']for t in learner.trace),
        'all_local_types_valid':all(p['subject_type_valid']for p in proofs),
        'all_dependencies_preexist':all(p['all_dependencies_preexist']for p in proofs),
        'ablation_confirmed':bool(ablations)and all(a['candidate_disappears']and a['initial_observations_untouched']for a in ablations),
        'causal_ablations':ablations,'scene_none':True,'external_user_inputs':0,'external_learning_objectives':0,
        'random_action_selection':False,'trace_hash':fingerprint(learner.trace),'trace':learner.trace,
        'final_knowledge':learner.knowledge,'stop_reason':learner.trace[-1]['report']['status']if learner.trace else'none'}


def episode(fixture,mode,budget):
    world=EvidenceEnvironment(fixture['hidden_environment'],budget)
    learner=GoalFreeLearner(fixture['initial'],world.verify,mode)
    # Random generation of the environment has finished. Random action selection
    # would fail this run; core inquiry uses learned types and evidence instead.
    with (
        patch('random.choice',side_effect=AssertionError('random_action_selection')),
        patch('random.shuffle',side_effect=AssertionError('random_action_selection')),
        patch('random.random',side_effect=AssertionError('random_action_selection')),
    ):
        for _ in range(budget+2):
            if len(world.calls)>=budget:break
            r=learner.step()
            if r['status']in('waiting','disabled','state_limit'):break
    result=describe(learner,fixture['hidden_environment'],world,budget)
    result.update(seed=fixture['seed'],availability=fixture['availability'])
    return result


def continuation(fixture):
    world=EvidenceEnvironment(fixture['hidden_environment'],32)
    learner=GoalFreeLearner(fixture['initial'],world.verify)
    for _ in range(16):learner.step()
    calls=len(world.calls);known=fingerprint(learner.knowledge)
    learner.state['paused']=True;pause=learner.step()
    assert len(world.calls)==calls and fingerprint(learner.knowledge)==known
    learner.state['paused']=False
    for _ in range(16):learner.step()
    uninterrupted=episode(fixture,'recursive',32)
    # Ignore the explicit paused tick when comparing cognition/event traces.
    active=[r for r in learner.trace if r['report']['status']!='paused']
    for i,r in enumerate(active):r['tick']=i
    same=fingerprint(active)==uninterrupted['trace_hash']
    return {'seed':fixture['seed'],'pause_status':pause['status'],'pause_queries':0,'pause_knowledge_unchanged':True,
        'uninterrupted_and_resumed_trace_identical':same,'no_new_user_input':True,
        'queries':len(world.calls),'new_facts':len(learner.commits)}


def prepare(directory,seeds):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    fixtures=[environment(seed,.8)for seed in seeds]
    fixtures.extend(environment(seed,availability)for availability in(0,.15)for seed in list(seeds)[:8])
    write(directory/'environments.frozen.json',fixtures)
    names=['curiosity.py','curiosity_goal_free_study.py']
    for name in names:
        p=directory/'frozen-source'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes())
    manifest={'stage':'II_goal_free_inquiry','seeds':list(seeds),'budgets':[16,64,128],
        'source_sha256':{n:sha(ROOT/n)for n in names},'environments_sha256':sha(directory/'environments.frozen.json'),
        'success_criteria':['no_external_learning_objective','knowledge_grounded_new_candidates',
            'verified_changes_only','new_evidence_enables_further_candidates','exposure_ablation_confirms_dependency'],
        'not_success_gates':['efficiency','task_accuracy','zero_redundancy','maximum_fact_count'],
        'learner_input':'initial typed symbols and observed facts, scene=None, evidence verifier, budget only',
        'selection_or_reward_mechanism_added':False,'production_core_modified':False,
        'limits':'engineered curiosity mechanism; synthetic behavior evidence, not subjective desire or general autonomous learning'}
    write(directory/'manifest.json',manifest);return manifest


def run(directory):
    directory=Path(directory);m=json.loads((directory/'manifest.json').read_text())
    if(directory/'started.json').exists():raise ValueError('run_already_started')
    for name,h in m['source_sha256'].items():
        if sha(ROOT/name)!=h or sha(directory/'frozen-source'/name)!=h:raise ValueError('frozen_source_changed')
    if sha(directory/'environments.frozen.json')!=m['environments_sha256']:raise ValueError('frozen_environment_changed')
    write(directory/'started.json',{'started':True});fixtures=json.loads((directory/'environments.frozen.json').read_text());rows=[]
    with(directory/'episodes.jsonl').open('w')as log:
        for fixture in fixtures:
            for budget in m['budgets']if fixture['availability']==.8 else[64]:
                for mode in('off','initial_only','recursive'):
                    r=episode(fixture,mode,budget);rows.append(r);log.write(json.dumps(r,ensure_ascii=False)+'\n');log.flush()
    dense=[f for f in fixtures if f['availability']==.8]
    replays=[]
    for f in dense[:4]:
        a=episode(f,'recursive',32);b=episode(f,'recursive',32)
        replays.append({'seed':f['seed'],'same_environment_same_trace':a['trace_hash']==b['trace_hash']})
    pauses=[continuation(f)for f in dense[:4]]
    write(directory/'replay-controls.json',replays);write(directory/'pause-resume-controls.json',pauses)
    summary=[]
    for availability in(0,.15,.8):
        for budget in m['budgets']if availability==.8 else[64]:
            for mode in('off','initial_only','recursive'):
                rs=[r for r in rows if r['availability']==availability and r['allocated_queries']==budget and r['mode']==mode]
                summary.append({'availability':availability,'budget':budget,'mode':mode,'episodes':len(rs),
                    'queries':sum(r['actual_queries']for r in rs),'new_facts':sum(r['verified_new_facts']for r in rs),
                    'recursive_attempts':sum(r['recursive_attempts']for r in rs),
                    'recursive_growth_steps':sum(r['recursive_growth_steps']for r in rs),
                    'episodes_with_recursive_growth':sum(r['recursive_growth_steps']>0 for r in rs),
                    'ablation_confirmed_episodes':sum(r['ablation_confirmed']for r in rs),
                    'repeated_queries':sum(r['repeated_queries']for r in rs),
                    'wrong_fact_writes':sum(r['wrong_fact_writes']for r in rs)})
    write(directory/'summary.json',summary)
    result={'stage':'II','episodes':len(rows),'dense_environment_seeds':len(dense),
        'external_learning_objectives':0,'external_user_inputs':0,'wrong_fact_writes':sum(r['wrong_fact_writes']for r in rows),
        'all_local_types_valid':all(r['all_local_types_valid']for r in rows),
        'all_dependencies_preexist':all(r['all_dependencies_preexist']for r in rows),
        'all_query_budgets_respected':all(r['actual_queries']<=r['allocated_queries']for r in rows),
        'deterministic_replays':all(r['same_environment_same_trace']for r in replays),
        'pause_resume_consistent':all(r['uninterrupted_and_resumed_trace_identical']for r in pauses),
        'selection_mechanism_added':False,'production_core_modified':False,
        'claim':'goal-free, knowledge-grounded recursive inquiry behavior under the supplied mechanism; no efficiency/subjective-motivation claim'}
    write(directory/'result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['prepare','run']);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seed-start',type=int,default=240);p.add_argument('--seeds',type=int,default=16);a=p.parse_args()
    print(json.dumps(prepare(a.output,range(a.seed_start,a.seed_start+a.seeds))if a.command=='prepare'else run(a.output),ensure_ascii=False,indent=2))
