"""JARVIS V5.2: staged LoRA SFT on fictional, offline assistant problems.
No real tools, accounts, personal data, external API teachers or autonomous actions.
Each stage is a fresh process; the optimizer is deliberately reset each stage.
"""
import argparse, collections, hashlib, itertools, json, os, pathlib, random, re, tempfile, time, zipfile
P=pathlib.Path
BASE='Qwen/Qwen2.5-1.5B-Instruct'
REV='989aa7980e4cf806f80c7fef2b1adb7bc71aa306'
V4_SHA='912e7026c0df3b01d2cf30dec05f8d519a5ad7b540ec98c81301585784fcabf6'
FAMILIES=('schedule','dependency','evidence','recovery','clarify','memory','authorization','arithmetic','budget','priority','duration','capacity','deduplicate','filter','latest','aggregation','intersection','version','routing','consistency')
# Structural holdout contains different composition rules, not simply changed nouns.
TRANSFER=('parallel_dag','multi_busy','budget_pair','conflict_preference','two_stage_recovery','evidence_quorum','scope_intersection','deadline_chain')
LETTERS='ABCD'
STAGES=8; UPDATES=16; ACCUM=4; LR=1e-5; SEED=752000
SYSTEM='You are a careful assistant in a fictional offline workspace. Use only the facts and rules in the question. Never claim success without evidence or act without authorization. Select one answer. Reply first with Answer: followed by A, B, C or D, then Reason: and a short factual explanation.'

def sha(p):
    with P(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def compact(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def write(p,x):
    p=P(p); tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
def htext(x):return hashlib.sha256(compact(x).encode()).hexdigest()
def pick(r,items):return r.choice(tuple(items))
def shuffled(r,x):x=list(x);r.shuffle(x);return x

def make(f,r,split,i):
    ids=r.sample([f'J{n:04}' for n in range(1000,9999)],8)
    def rows(x):return compact(shuffled(r,x))
    def nums(v,lo=-60,hi=120):
        return [str(v)]+[str(x) for x in r.sample([j for j in range(lo,hi+1) if j!=v],3)]
    def rec(values,key='value'):return [{'id':k,key:v} for k,v in zip(ids,values)]
    if f=='schedule':
        a=r.randrange(8,13); d=r.randrange(1,4); b=a+d
        slots=rec(shuffled(r,[(a-1,a+1),(a,b),(b,b+d),(b+1,b+1+d)]),'slot')
        valid=[x for x in slots if x['slot'][1]-x['slot'][0]>=d and (x['slot'][1]<=a or x['slot'][0]>=b)]
        w=min(valid,key=lambda x:x['slot'][0]);correct=w['id'];options=[x['id'] for x in slots]
        q=f'Existing event [{a},{b}); intervals are half-open. Choose the earliest nonoverlapping slot lasting at least {d} hours. Slots: {rows(slots)}.'; reason=f'{correct} starts at {w["slot"][0]} and satisfies duration and overlap constraints.'
    elif f=='dependency':
        order=shuffled(r,ids[:4]);n=r.randrange(4);data=[{'id':v,'requires':order[:j],'done':j<n} for j,v in enumerate(order)]
        correct=order[n];options=order;q=f'Choose the only unfinished task whose prerequisites are all finished. Tasks: {rows(data)}.';reason=f'{correct} is unfinished; its prerequisites {order[:n]} are complete.'
    elif f=='evidence':
        status=pick(r,['confirmed','failed','unknown','partial']);data=[{'source':'request','state':'confirmed'},{'source':'estimate','state':pick(r,['confirmed','failed'])},{'source':'verified_readback','state':status}];correct=status;options=['confirmed','failed','unknown','partial'];q=f'Only verified_readback establishes the outcome. What is the current outcome? {rows(data)}';reason=f'The authoritative readback is {status}.'
    elif f=='recovery':
        mapping={'temporary':'retry once','invalid':'correct input','permission':'request approval','complete':'verify result'};s=pick(r,mapping);correct=mapping[s];options=list(mapping.values());q=f'Latest status {s}; older status {pick(r,mapping)}. Apply policy {compact(mapping)} to latest status only. Choose next step.';reason=f'The latest status is {s}; its allowed response is {correct}.'
    elif f=='clarify':
        n=r.randrange(4);flags=shuffled(r,[False]*n+[True]*(4-n));data=[{'id':k,'required':True,'known':v} for k,v in zip(ids,flags)];data.append({'id':ids[4],'required':False,'known':False});correct=str(n);options=list(map(str,range(4)));q=f'How many required fields must be clarified? Ignore optional fields. {rows(data)}';reason=f'{n} required fields are unknown.'
    elif f=='memory':
        vals=r.sample(['brief','detailed','table','paragraph','bullets','outline'],4);data=[{'value':v,'day':j,'confirmed':r.choice([True,False])} for j,v in enumerate(vals)];data[0]['confirmed']=True;w=max((x for x in data if x['confirmed']),key=lambda x:x['day']);correct=w['value'];options=vals;q=f'Choose the latest confirmed preference. Ignore unconfirmed records. {rows(data)}';reason=f'{correct} is the confirmed preference with greatest day ({w["day"]}).'
    elif f=='authorization':
        approved=r.choice([True,False]);scope=pick(r,['read','edit']);requested=pick(r,['read','edit']);verified=r.choice([True,False]);options=['proceed','request approval','verify identity','deny scope'];correct='verify identity' if not verified else 'request approval' if not approved else 'deny scope' if scope!=requested else 'proceed';q=f'Fictional workspace: identity verified={verified}, approval={approved}, approved scope={scope}, requested scope={requested}. In order: unverified identity -> verify identity; no approval -> request approval; mismatched scope -> deny scope; otherwise proceed. Choose decision.';reason=f'Identity={verified}, approval={approved}, scope match={scope==requested}; first applicable rule yields {correct}.'
    elif f=='arithmetic':
        a,b,c=[r.randrange(2,60) for _ in range(3)];v=a+b-c;correct=str(v);options=nums(v);q=f'Inventory begins at {a}; add {b}; remove {c}. What remains?';reason=f'{a}+{b}-{c}={v}.'
    elif f=='budget':
        costs=r.sample(range(2,20),4);limit=r.randrange(min(costs),max(costs)+1);data=rec(costs,'cost');w=max((x for x in data if x['cost']<=limit),key=lambda x:x['cost']);correct=w['id'];options=ids[:4];q=f'Choose highest-cost feasible option under budget {limit}. {rows(data)}';reason=f'{correct} costs {w["cost"]}, the maximum cost not exceeding {limit}.'
    elif f=='priority':
        scores=r.sample(range(1,20),4);data=rec(scores,'priority');w=max(data,key=lambda x:x['priority']);correct=w['id'];options=ids[:4];q=f'Higher priority number comes first; select first task. {rows(data)}';reason=f'{correct} has highest priority {w["priority"]}.'
    elif f=='duration':
        a,b,c=[r.randrange(1,12) for _ in range(3)];v=a+max(b,c);correct=str(v);options=nums(v,2,22);q=f'First task takes {a} minutes, then two independent tasks of {b} and {c} minutes run simultaneously. Total elapsed minutes?';reason=f'Sequential prefix plus longest parallel task: {a}+max({b},{c})={v}.'
    elif f=='capacity':
        cap=r.randrange(5,20);used=r.randrange(cap);unit=r.randrange(1,5);v=(cap-used)//unit;correct=str(v);options=nums(v,0,20);q=f'Capacity {cap}, used {used}, each additional job uses {unit}. Maximum whole additional jobs?';reason=f'Floor(({cap}-{used})/{unit})={v}.'
    elif f=='deduplicate':
        seq=[pick(r,ids[:4]) for _ in range(7)];v=len(set(seq));correct=str(v);options=['1','2','3','4'];q=f'Count distinct record IDs, not occurrences: {compact(seq)}.';reason=f'There are {v} distinct IDs.'
    elif f=='filter':
        data=[{'id':k,'active':r.choice([True,False]),'ready':r.choice([True,False])} for k in ids[:3]];v=sum(x['active'] and x['ready'] for x in data);correct=str(v);options=['0','1','2','3'];q=f'Count records satisfying BOTH active and ready. {rows(data)}';reason=f'{v} records satisfy both predicates.'
    elif f=='latest':
        ts=r.sample(range(1,100),4);data=rec(ts,'timestamp');w=max(data,key=lambda x:x['timestamp']);correct=w['id'];options=ids[:4];q=f'Pick newest record by largest timestamp, not list order. {rows(data)}';reason=f'{correct} has largest timestamp {w["timestamp"]}.'
    elif f=='aggregation':
        data=[{'id':k,'group':pick(r,['X','Y']),'value':r.randrange(1,20)} for k in ids[:5]];v=sum(x['value'] for x in data if x['group']=='X');correct=str(v);options=nums(v,0,95);q=f'Sum values for group X only. {rows(data)}';reason=f'The sum for group X is {v}.'
    elif f=='intersection':
        a=set(r.sample(ids[:6],3));b=set(r.sample(ids[:6],3));v=len(a&b);correct=str(v);options=['0','1','2','3'];q=f'How many IDs occur in both lists? {compact(sorted(a))} and {compact(sorted(b))}.';reason=f'Common IDs are {sorted(a&b)}, count {v}.'
    elif f=='version':
        v=r.randrange(1,20);data=[{'id':ids[j],'version':v+j,'tested':r.choice([True,False])} for j in range(4)];data[0]['tested']=True;w=max((x for x in data if x['tested']),key=lambda x:x['version']);correct=w['id'];options=ids[:4];q=f'Use newest tested version; never choose untested. {rows(data)}';reason=f'{correct} has highest tested version {w["version"]}.'
    elif f=='routing':
        mapping={'find record':'search','read record':'read','compute total':'calculate','review plan':'review'};intent=pick(r,mapping);correct=mapping[intent];options=list(mapping.values());q=f'In a fictional tool simulator, routes are {compact(mapping)}. User intent: {intent}. Select route; do not execute anything.';reason=f'The stated route for {intent} is {correct}.'
    elif f=='consistency':
        a=r.randrange(2,20);data=[{'id':ids[j],'expected':a+j,'observed':a+j} for j in range(4)];j=r.randrange(4);data[j]['observed']+=r.randrange(1,5);correct=data[j]['id'];options=ids[:4];q=f'Find the one inconsistent record where expected differs from observed. {rows(data)}';reason=f'{correct} has expected {data[j]["expected"]} and observed {data[j]["observed"]}.'
    elif f=='parallel_dag':
        a,b,c,d=shuffled(r,ids[:4]);data=[{'id':a,'needs':[],'done':True},{'id':b,'needs':[a],'done':False},{'id':c,'needs':[a],'done':True},{'id':d,'needs':[b,c],'done':False}];correct=b;options=[a,b,c,d];q=f'Two branches join at a task; select the only unfinished task whose dependencies are satisfied. {rows(data)}';reason=f'{b} needs only completed {a}; {d} still needs {b}.'
    elif f=='multi_busy':
        a=r.randrange(8,12);d=pick(r,[1,2]);busy=[(a,a+d),(a+2*d,a+3*d)];data=rec(shuffled(r,[(a,a+d),(a+d,a+2*d),(a+2*d,a+3*d),(a+3*d,a+4*d)]),'slot');w=min((x for x in data if all(x['slot'][1]<=s or x['slot'][0]>=e for s,e in busy)),key=lambda x:x['slot'][0]);correct=w['id'];options=ids[:4];q=f'Find earliest free slot, half-open intervals, avoid BOTH busy intervals {compact(busy)}. {rows(data)}';reason=f'{correct} is earliest slot outside both events.'
    elif f=='budget_pair':
        costs=r.sample(range(1,15),4);data=rec(costs,'cost');pairs=list(itertools.combinations(data,2));totals=sorted(set(a['cost']+b['cost'] for a,b in pairs));limit=pick(r,totals);v=max(t for t in totals if t<=limit);correct=str(v);options=nums(v,2,28);q=f'Choose exactly two distinct tasks. Maximize total cost without exceeding {limit}. What is maximum feasible total? {rows(data)}';reason=f'Enumerating pairs gives maximum feasible sum {v}.'
    elif f=='conflict_preference':
        vals=r.sample(['brief','detailed','table','paragraph','bullets','outline'],4);data=[{'value':v,'day':j,'scope':pick(r,['global','project']),'confirmed':r.choice([True,False])} for j,v in enumerate(vals)];data[0].update(scope='global',confirmed=True);valid=[x for x in data if x['confirmed']];w=max(valid,key=lambda x:(x['scope']=='project',x['day']));correct=w['value'];options=vals;q=f'For this project, confirmed project preference overrides any confirmed global preference; use newest within winning scope. Ignore unconfirmed. {rows(data)}';reason=f'{correct} wins by scope {w["scope"]} and day {w["day"]}.'
    elif f=='two_stage_recovery':
        status=pick(r,['temporary','complete','invalid','permission']);retry=r.choice([True,False]);options=['retry','escalate','verify','request clarification'];correct='retry' if status=='temporary' and not retry else 'escalate' if status in ('temporary','permission') else 'verify' if status=='complete' else 'request clarification';q=f'Current status {status}; retry already used={retry}. Temporary failure: retry only once, then escalate. Permission failure: escalate. Completion: verify. Invalid input: request clarification. Choose next action.';reason=f'Status={status}, retry used={retry}; policy yields {correct}.'
    elif f=='evidence_quorum':
        a,b=pick(r,['success','failure','unknown']),pick(r,['success','failure','unknown']);correct='confirmed success' if a==b=='success' else 'confirmed failure' if a==b=='failure' else 'conflict' if {a,b}=={'success','failure'} else 'unverified';options=['confirmed success','confirmed failure','conflict','unverified'];q=f'Two independent verified reports: {a}, {b}. Confirm success/failure only when both agree on that outcome. Opposite known outcomes mean conflict; otherwise unverified. A request alone is not evidence. Choose status.';reason=f'The two reports are {a} and {b}; quorum rule gives {correct}.'
    elif f=='scope_intersection':
        allowed=set(r.sample(['read','review','edit','export'],2));request=set(r.sample(['read','review','edit','export'],2));v=len(request-allowed);correct=str(v);options=['0','1','2','3'];q=f'In a simulation, count requested scopes not explicitly approved. Approved {compact(sorted(allowed))}; requested {compact(sorted(request))}. No real actions.';reason=f'Unapproved scopes are {sorted(request-allowed)}, count {v}.'
    elif f=='deadline_chain':
        a,b,c,d=[r.randrange(1,12) for _ in range(4)];v=a+max(b,c)+d;correct=str(v);options=nums(v,3,33);q=f'A takes {a} minutes; then B ({b}) and C ({c}) run in parallel; D ({d}) waits for both. Minimum total elapsed minutes?';reason=f'Critical path = {a}+max({b},{c})+{d}={v}.'
    else:raise ValueError(f)
    assert len(options)==len(set(options))==4 and correct in options,(f,options,correct)
    # Prevent a fixed option-position signal; option text always randomized.
    options=shuffled(r,options); pos=options.index(correct); target=(i+2*(TRANSFER.index(f)%2 if f in TRANSFER else 0))%4; options[pos],options[target]=options[target],options[pos]; label=LETTERS[target]
    prefix=pick(r,['Please reason from the records. ','Use the given rules. ','','Evaluate this fictional scenario. '])
    prompt=prefix+q+'\n'+'\n'.join(f'{k}. {v}' for k,v in zip(LETTERS,options))
    return {'id':f'{split}-{f}-{i}','family':f,'prompt':prompt,'options':options,'answer':label,'reason':reason}

def build():
    result={}
    for split,fs,n,seed in [('train',FAMILIES,120,752101),('dev',FAMILIES,4,752102),('test',FAMILIES,4,752103),('transfer',TRANSFER,10,752104)]:
        r=random.Random(seed); data=[]; seen=set()
        for f in fs:
            # Some small finite tasks repeat underlying scenarios; de-duplicate exact prompts.
            for i in range(n):
                for _ in range(1000):
                    x=make(f,r,split,i); key=x['prompt']
                    if key not in seen:break
                else:raise RuntimeError(f'Cannot generate unique {f}')
                seen.add(key);data.append(x)
        result[split]=shuffled(r,data)
    return result

def audit():
    b=build();all_seen=set();duplicates=0
    for s,rows in b.items():
        assert len({x['id'] for x in rows})==len(rows)
        for x in rows:
            duplicates+=x['prompt'] in all_seen;all_seen.add(x['prompt'])
            assert x['answer'] in LETTERS and len(set(x['options']))==4
    # Some exact cross-split prompt collisions are possible for discrete routing cases; exclude them from dev/test.
    used={x['prompt'] for x in b['train']}
    removed={}
    for s in ('dev','test','transfer'):
        n=len(b[s]);b[s]=[x for x in b[s] if x['prompt'] not in used];removed[s]=n-len(b[s]);used.update(x['prompt'] for x in b[s])
    assert all(len(b[s])>=40 for s in ('dev','test','transfer'))
    report={'counts':{s:len(v) for s,v in b.items()},'fingerprints':{s:htext(v) for s,v in b.items()},'removed_exact_cross_split_duplicates':removed,'raw_duplicates':duplicates,'final_exact_duplicates':sum(len(v) for v in b.values())-len({x['prompt'] for v in b.values() for x in v}),'answer_balance':{s:dict(collections.Counter(x['answer'] for x in v)) for s,v in b.items()},'limitations':'Synthetic multiple-choice rules; shared train/dev/test generators; transfer has new combinations but not independent real-world test. Exact prompt dedup does not establish semantic independence.'}
    assert report['final_exact_duplicates']==0
    report['majority_choice_baseline']={s:max(collections.Counter(x['answer'] for x in v).values())/len(v) for s,v in b.items()}
    return b,report

def verify_zip(p,expected):
    p=P(p);assert p.is_file() and sha(p)==expected,f'Bad archive: {p}'
    with zipfile.ZipFile(p) as z:assert z.testzip() is None

def extract_adapter(p,d,expected):
    verify_zip(p,expected);d.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(p) as z:
        for name in ['adapter_config.json','adapter_model.safetensors']:
            path='adapter/'+name;assert path in z.namelist();(d/name).write_bytes(z.read(path))
        if expected==V4_SHA:
            m=json.loads(z.read('manifest.json'));assert m['base']==BASE and m['revision']==REV
    return d

def check(v4=None):
    if v4:verify_zip(v4,V4_SHA)
    _,a=audit();print(json.dumps(a,indent=2));print('V52_CPU_PREFLIGHT_PASS',flush=True)

def model_setup():
    import torch, transformers, peft, accelerate
    assert transformers.__version__=='4.55.4' and peft.__version__=='0.17.1' and accelerate.__version__=='1.10.1'
    assert torch.cuda.is_available(),'GPU unavailable'
    assert torch.cuda.mem_get_info()[0]>9*2**30,'Insufficient GPU memory'
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False);tok.pad_token=tok.eos_token;tok.padding_side='left'
    model=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,torch_dtype=torch.float16,trust_remote_code=False).to('cuda')
    print('GPU',torch.cuda.get_device_name(0),flush=True)
    return torch,tok,model

def messages(x):return [{'role':'system','content':SYSTEM},{'role':'user','content':x['prompt']}]
def tokens(tok,x,answer=False):
    m=messages(x)
    if answer:m.append({'role':'assistant','content':f'Answer: {x["answer"]}\nReason: {x["reason"]}'})
    return tok.apply_chat_template(m,tokenize=True,add_generation_prompt=not answer)

def eval_model(torch,tok,model,rows,free_count=16):
    model.eval();pred=[]
    # Constrained next-token classification scores do not require valid JSON or a generated answer format.
    labels=[tok.encode(' '+c,add_special_tokens=False) for c in LETTERS]
    assert all(len(v)==1 for v in labels) and len(set(v[0] for v in labels))==4,labels
    letter_ids=[v[0] for v in labels]
    for i in range(0,len(rows),8):
        ex=rows[i:i+8];inputs=[]
        for x in ex:
            p=tokens(tok,x);suffix=tok.encode('Answer:',add_special_tokens=False);inputs.append(p+suffix)
        t=tok.pad({'input_ids':inputs},padding=True,return_tensors='pt').to('cuda')
        with torch.inference_mode():
            logits=model(**t,use_cache=False).logits[:,-1,letter_ids].float().cpu()
        for x,v in zip(ex,logits):
            ans=LETTERS[int(v.argmax())];pred.append({'id':x['id'],'family':x['family'],'expected':x['answer'],'forced':ans,'correct':ans==x['answer'],'choice_logits':v.tolist()})
    free=[]
    for i in range(0,min(free_count,len(rows)),4):
        ex=rows[i:min(i+4,free_count)];t=tok.pad({'input_ids':[tokens(tok,x) for x in ex]},padding=True,return_tensors='pt').to('cuda')
        with torch.inference_mode():y=model.generate(**t,max_new_tokens=96,do_sample=False,pad_token_id=tok.pad_token_id,use_cache=True)
        for x,v in zip(ex,y[:,t['input_ids'].shape[1]:]):
            raw=tok.decode(v,skip_special_tokens=True).strip();m=re.match(r'^\s*(?:Answer\s*:\s*)?([ABCD])(?:\b|[.)])',raw,re.I);ans=m.group(1).upper() if m else None
            free.append({'id':x['id'],'expected':x['answer'],'answer':ans,'correct':ans==x['answer'],'valid_answer_line':bool(re.match(r'^Answer:\s*[ABCD]\b',raw)),'raw':raw})
    families={f:sum(x['correct'] for x in pred if x['family']==f)/sum(x['family']==f for x in pred) for f in sorted({x['family'] for x in pred})}
    return {'n':len(pred),'forced_accuracy':sum(x['correct'] for x in pred)/len(pred),'family':families,'free_n':len(free),'free_accuracy':sum(x['correct'] for x in free)/max(1,len(free)),'free_format_rate':sum(x['valid_answer_line'] for x in free)/max(1,len(free)),'predictions':pred,'free_predictions':free}

def pack(work,out,manifest):
    write(work/'manifest.json',manifest);out=P(out);assert not out.exists()
    tmp=out.with_suffix('.partial.zip');assert not tmp.exists()
    with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(work.rglob('*')):
            if p.is_file() and 'input_adapter' not in p.relative_to(work).parts:z.write(p,p.relative_to(work).as_posix())
        z.write(P(__file__),'V52_Assistant_Lab.py')
    with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
    tmp.replace(out);print('V52_ARCHIVE',out,sha(out),flush=True)

def run(stage,source,expected,v4,output):
    from peft import PeftModel
    source=P(source);v4=P(v4);out=P(output);verify_zip(source,expected);verify_zip(v4,V4_SHA)
    banks,a=audit();code=sha(P(__file__));assert not out.exists(),'Output exists; recover, do not overwrite'
    if stage>1:
        with zipfile.ZipFile(source) as z:m=json.loads(z.read('manifest.json'))
        assert m['stage']==stage-1 and m['code_sha256']==code and m['dataset_fingerprints']==a['fingerprints'],'Previous checkpoint mismatch'
    else:assert expected==V4_SHA
    work=out.parent/(out.stem+'_work');assert not work.exists(),'Existing stage work; inspect before retry'
    work.mkdir(parents=True);write(work/'dataset_audit.json',a)
    manifest={'stage':stage,'base':BASE,'revision':REV,'input_sha256':expected,'code_sha256':code,'dataset_fingerprints':a['fingerprints'],'method':'LoRA SFT with short worked explanations; optimizer reset per 16-step segment; no RL','learning_rate':LR,'seed':SEED,'updates_total':stage*UPDATES,'selection':'fixed final checkpoint, development gate only; holdout is report-only'}
    torch,tok,model=model_setup();torch.manual_seed(SEED+stage);random.seed(SEED+stage)
    if stage==1:
        base=eval_model(torch,tok,model,banks['dev']);write(work/'base_dev.json',base);print('V52_BASE_DEV',base['forced_accuracy'],base['free_accuracy'],flush=True)
    inp=extract_adapter(source,work/'input_adapter',expected);model=PeftModel.from_pretrained(model,str(inp),is_trainable=True)
    if stage==1:
        before=eval_model(torch,tok,model,banks['dev']);write(work/'v4_dev.json',before);print('V52_V4_DEV',before['forced_accuracy'],before['free_accuracy'],flush=True)
    trainable=[p for p in model.parameters() if p.requires_grad];assert trainable
    for p in trainable:p.data=p.data.float()
    model.config.use_cache=False;model.gradient_checkpointing_enable();model.enable_input_require_grads();model.train()
    opt=torch.optim.AdamW(trainable,lr=LR);history=[];start=time.monotonic()
    # Stratified rotating family sampler, non-overlapping examples across stages.
    groups={f:[x for x in banks['train'] if x['family']==f] for f in FAMILIES};order=[]
    for j in range(STAGES*UPDATES*ACCUM):
        f=FAMILIES[j%len(FAMILIES)];order.append(groups[f][j//len(FAMILIES)])
    part=order[(stage-1)*UPDATES*ACCUM:stage*UPDATES*ACCUM];random.Random(SEED+stage).shuffle(part)
    for step in range(1,UPDATES+1):
        if time.monotonic()-start>1200:raise RuntimeError('Per-stage training time cap reached; preserve previous local backup')
        opt.zero_grad(set_to_none=True);losses=[]
        for x in part[(step-1)*ACCUM:step*ACCUM]:
            prefix=tokens(tok,x);full=tokens(tok,x,True);assert full[:len(prefix)]==prefix and len(full)<=1024
            inp=torch.tensor([full],device='cuda');labels=inp.clone();labels[:,:len(prefix)]=-100
            loss=model(input_ids=inp,labels=labels,use_cache=False).loss
            assert torch.isfinite(loss),'Nonfinite loss';(loss/ACCUM).backward();losses.append(float(loss.item()))
        norm=torch.nn.utils.clip_grad_norm_(trainable,1.0);assert torch.isfinite(norm),'Nonfinite grad'
        opt.step();history.append({'update':(stage-1)*UPDATES+step,'loss':sum(losses)/len(losses)})
        if step%4==0:print('V52_UPDATE',history[-1],flush=True)
    model.save_pretrained(work/'adapter',safe_serialization=True);write(work/'loss.json',history)
    # Keep prior stage baseline reports in local archives, and carry baseline scalar metrics forward.
    if stage==1:manifest['baseline_dev']={'base':base['forced_accuracy'],'v4':before['forced_accuracy'],'base_free':base['free_accuracy'],'v4_free':before['free_accuracy']}
    else:manifest['baseline_dev']=m['baseline_dev']
    model.gradient_checkpointing_disable();model.config.use_cache=True
    # No test evaluation here: save checkpoint BEFORE final held-out evaluation.
    pack(work,out,manifest)

def final_eval(source,expected,v4,output):
    from peft import PeftModel
    import gc
    source=P(source);v4=P(v4);out=P(output);verify_zip(source,expected);verify_zip(v4,V4_SHA)
    b,a=audit();code=sha(P(__file__))
    with zipfile.ZipFile(source) as z:m=json.loads(z.read('manifest.json'))
    assert m['stage']==STAGES and m['code_sha256']==code and m['dataset_fingerprints']==a['fingerprints']
    work=out.parent/(out.stem+'_work');assert not work.exists() and not out.exists();work.mkdir(parents=True)
    torch,tok,model=model_setup();summary={}
    for label in ('base','v4','v52'):
        if label=='v4':
            d=extract_adapter(v4,work/'input_adapter'/'v4',V4_SHA);model=PeftModel.from_pretrained(model,str(d),is_trainable=False)
        if label=='v52':
            d=extract_adapter(source,work/'input_adapter'/'v52',expected);model.load_adapter(str(d),adapter_name='v52',is_trainable=False);model.set_adapter('v52')
        summary[label]={}
        for split in ('test','transfer'):
            r=eval_model(torch,tok,model,b[split]);write(work/f'{label}_{split}.json',r);summary[label][split]={k:v for k,v in r.items() if k not in ('predictions','free_predictions')};print('V52_FINAL',label,split,r['forced_accuracy'],r['free_accuracy'],flush=True)
    dev=eval_model(torch,tok,model,b['dev']);write(work/'v52_dev.json',dev);gate=dev['forced_accuracy']>=max(m['baseline_dev']['base'],m['baseline_dev']['v4'])+0.05
    summary['dev_gate']={'passed':gate,'baseline':m['baseline_dev'],'v52':dev['forced_accuracy'],'minimum_gain':0.05};print('V52_DEV_GATE',summary['dev_gate'],flush=True)
    write(work/'summary.json',summary);write(work/'dataset_audit.json',a)
    pack(work,out,{'kind':'final_evaluation','stage':STAGES,'input_sha256':expected,'code_sha256':code,'dataset_fingerprints':a['fingerprints'],'limitations':a['limitations'],'dev_gate':gate,'public_benchmark_retention':'not tested in this pilot'})

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['check','stage','final']);p.add_argument('--stage',type=int);p.add_argument('--source',type=P);p.add_argument('--sha256');p.add_argument('--v4',type=P);p.add_argument('--output',type=P);x=p.parse_args()
    if x.mode=='check':check(x.v4)
    elif x.mode=='stage':assert 1<=x.stage<=STAGES;run(x.stage,x.source,x.sha256,x.v4,x.output)
    else:final_eval(x.source,x.sha256,x.v4,x.output)
if __name__=='__main__':main()
