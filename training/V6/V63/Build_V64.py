"""Build V6.4 as a separate candidate; preserve V6.2 and V6.3."""
from pathlib import Path
import hashlib, json, subprocess, sys

src=Path(__file__).resolve().parent
dst=src.parent/"V64"
if dst.exists():
    raise SystemExit("V64 already exists; refusing overwrite.")
s=(src/"Assistant_Pilot.py").read_text(encoding="utf-8")
helper='''def complete_json_object(text):
    """Detect a completed first object; never repair or execute extra output."""
    try:
        obj, end = json.JSONDecoder().raw_decode(text.lstrip())
        return isinstance(obj, dict)
    except (ValueError, TypeError):
        return False

'''
anchor="def evaluate(args):"
assert s.count(anchor)==1
s=s.replace(anchor,helper+anchor)
old="from transformers import AutoTokenizer, AutoModelForCausalLM"
assert s.count(old)==1
s=s.replace(old,old+", StoppingCriteria, StoppingCriteriaList")
anchor='    assert torch.cuda.is_available(),"GPU required"'
assert s.count(anchor)==1
s=s.replace(anchor,'''    class SingleObjectStop(StoppingCriteria):
        def __init__(self, tokenizer, start):
            self.tokenizer=tokenizer
            self.start=start
        def __call__(self, input_ids, scores, **kwargs):
            return complete_json_object(self.tokenizer.decode(
                input_ids[0,self.start:],skip_special_tokens=True))
'''+anchor)
old="y=model.generate(**x,max_new_tokens=192,do_sample=False,pad_token_id=tok.eos_token_id)"
assert s.count(old)==1
s=s.replace(old,"y=model.generate(**x,max_new_tokens=192,do_sample=False,pad_token_id=tok.eos_token_id,stopping_criteria=StoppingCriteriaList([SingleObjectStop(tok,x.input_ids.shape[1])]))")
# The strict original json.loads remains unchanged: trailing content is invalid.
dst.mkdir()
(dst/"Assistant_Pilot.py").write_text(s,encoding="utf-8")
launcher=(src/"Run_V63.py").read_text(encoding="utf-8").replace('SESSION="jarvis-v63"','SESSION="jarvis-v64"').replace('/content/v63_pilot','/content/v64_pilot')
(dst/"Run_V64.py").write_text(launcher,encoding="utf-8")
res=(src/"Run_V63_Resilient.py").read_text(encoding="utf-8").replace("import Run_V63 as base","import Run_V64 as base")
(dst/"Run_V64_Resilient.py").write_text(res,encoding="utf-8")
for f in dst.glob("*.py"): compile(f.read_text(),str(f),"exec")
def suite(path):
    return subprocess.check_output([sys.executable,"-c","import Assistant_Pilot as p,json; print(json.dumps(p.CASES,sort_keys=True))"],cwd=path)
assert suite(src)==suite(dst)
subprocess.run([sys.executable,str(dst/"Assistant_Pilot.py"),"check"],check=True)
sys.path.insert(0,str(dst))
from Assistant_Pilot import complete_json_object
assert complete_json_object('{"tool":"lookup","key":"a"}')
assert not complete_json_object('{"tool":"lookup","key":"a"')
assert not complete_json_object('["a"]')
assert not complete_json_object('prefix {"tool":"lookup"}')
assert complete_json_object('{"value":"a } b","tool":"note"}')
assert complete_json_object('{"tool":"finish"}{"tool":"note"}')
# Last assertion detects the first complete object, not permission to execute it.
# Strict parsing in evaluation still rejects concatenated JSON.
manifest={"type":"generation_boundary_only","baseline":"V63","suite_sha256":hashlib.sha256(suite(dst)).hexdigest(),"original_scoring_preserved":True,"strict_parser_preserved":True,"independent_holdout_pending":True,"source_sha256":hashlib.sha256((dst/"Assistant_Pilot.py").read_bytes()).hexdigest()}
(dst/"protocol_manifest.json").write_text(json.dumps(manifest,indent=2))
print("V64_BUILD_AND_PREFLIGHT_PASS",json.dumps(manifest))
