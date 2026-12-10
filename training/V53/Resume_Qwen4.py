"""Resume Qwen3 tournament; no training and no changes to prior results."""
import argparse, ast, base64, hashlib, json, pathlib, re, subprocess, time, zlib

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path("/mnt/c/Users/GOD/Downloads/jarvis_v53_results")
CLI = str(pathlib.Path.home()/".local/bin/colab")
SESSION = "jarvis-v53"
PARTS = ("assistant", "ifeval", "arc_challenge", "hellaswag")
SOURCE = HERE/"Tournament.py"
def sha(b): return hashlib.sha256(b).hexdigest()
SOURCE_SHA = sha(SOURCE.read_bytes())

def verify(part):
    p = OUT/f"qwen4_{part}.json"
    if not p.exists(): return None
    raw = p.read_bytes()
    assert sha(raw) == p.with_suffix(".sha256").read_text().strip()
    r = json.loads(raw)
    assert r["source_sha"] == SOURCE_SHA and r["model"] == "qwen4" and r["part"] == part
    return r

def preflight():
    found = {p:verify(p) for p in PARTS}
    assert found["assistant"] and found["ifeval"], "Missing baseline results"
    revs = {r["revision"] for r in found.values() if r}
    assert len(revs)==1, "Mixed model revisions"
    revision = revs.pop()
    assert re.fullmatch("[0-9a-f]{40}",revision)
    for p,r in found.items():
        print("VERIFIED" if r else "PENDING", p, flush=True)
    print("REVISION:",revision,flush=True)
    return found,revision

def cli(*args, code=None, timeout=80):
    r = subprocess.run([CLI,*args],input=code,text=True,stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,timeout=timeout)
    if r.returncode: raise RuntimeError(r.stdout[-3000:])
    return r.stdout

def balance():
    t=cli("usage",timeout=35)
    m=re.search(r"Current balance:\s*([\d.]+)",t)
    assert m,t
    return float(m.group(1))

def poll(code):
    return cli("exec","-s",SESSION,"--timeout","50",code=code)

def job(name, payload, revision, deadline, initial):
    # Exclusive job directory makes repeat status requests idempotent.
    root="/content/v53_recovery_"+SOURCE_SHA[:12]+"_"+revision[:12]
    code=f"""
import pathlib, subprocess, sys, json
root=pathlib.Path({root!r})
root.mkdir(exist_ok=True)
d=root/{name!r}
if not d.exists():
    try:
        d.mkdir()
        (d/'payload.py').write_text({payload!r})
        wrapper = "import pathlib, subprocess, sys, os\\n" + "d=pathlib.Path(__file__).parent\\n" + "with (d/'job.log').open('w') as f:\\n    r=subprocess.run([sys.executable,'-u',str(d/'payload.py')],stdout=f,stderr=subprocess.STDOUT)\\n" + "(d/'exit.tmp').write_text(str(r.returncode))\\n(d/'exit.tmp').replace(d/'exit')\\n"
        (d/'worker.py').write_text(wrapper)
        subprocess.Popen([sys.executable,str(d/'worker.py')],stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except FileExistsError:
        pass
if (d/'exit').exists():
    rc=(d/'exit').read_text().strip()
    print("V53_JOB_EXIT",rc)
    if rc != "0":
        print((d/'job.log').read_text(errors="replace")[-4000:])
else:
    print("V53_JOB_PENDING")
"""
    errors=0
    last_usage=0
    while time.monotonic()<deadline:
        if time.monotonic()-last_usage>60:
            if initial-balance()>=2:
                raise RuntimeError("2 CU soft guard reached; stop session")
            last_usage=time.monotonic()
        try:
            s=poll(code)
            errors=0
        except (RuntimeError,subprocess.TimeoutExpired) as e:
            errors+=1
            print("CONNECTION_RETRY",errors,str(e)[-300:],flush=True)
            if errors>=3: raise
            time.sleep(12); continue
        if "V53_JOB_EXIT 0" in s:
            print("JOB_COMPLETE",name,flush=True); return
        if "V53_JOB_EXIT" in s: raise RuntimeError(s[-4500:])
        if "V53_JOB_PENDING" not in s: raise RuntimeError(s[-1000:])
        print("JOB_RUNNING",name,flush=True)
        time.sleep(12)
    raise RuntimeError("Monitoring deadline reached; check runtime before retrying")

def recover(part,revision):
    code=f"""
import sys, json, pathlib
sys.path.insert(0,"/content")
from Tournament import emit
p=pathlib.Path("/content/jarvis_v53_results/qwen4_{part}.json")
emit(json.loads(p.read_text()))
"""
    s=poll(code)
    lines=[l.strip() for l in s.splitlines()]
    headers=[l for l in lines if l.startswith("V53_BEGIN ")]
    assert len(headers)==1 and "V53_END" in lines
    _,expected,size=headers[0].split()
    blocks={}
    for line in lines:
        if line.startswith("V53_BLOCK "):
            _,i,data=line.split(maxsplit=2)
            assert int(i) not in blocks
            blocks[int(i)]=data
    assert sorted(blocks)==list(range(len(blocks)))
    encoded="".join(blocks[i] for i in sorted(blocks))
    assert len(encoded)==int(size)
    raw=zlib.decompress(base64.b64decode(encoded,validate=True))
    assert sha(raw)==expected
    r=json.loads(raw)
    assert (r["model"],r["part"],r["source_sha"],r["revision"])==("qwen4",part,SOURCE_SHA,revision)
    p=OUT/f"qwen4_{part}.json"
    assert not p.exists(), "Refusing to overwrite result"
    temp=p.with_suffix(".tmp")
    temp.write_bytes(raw);temp.replace(p)
    p.with_suffix(".sha256").write_text(expected)
    assert verify(part)
    print("LOCAL_RESULT_VERIFIED:",p,flush=True)
    print("RESULT:",r["metrics"],flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    found,rev=preflight()
    if args.check or all(found.values()):
        print("V53_RESUME_PREFLIGHT_PASS",flush=True);return
    status=cli("status","-s",SESSION,timeout=35)
    assert "Status: IDLE" in status and "Hardware: T4" in status,status
    initial=balance()
    deadline=time.monotonic()+1500
    print(cli("upload","-s",SESSION,str(SOURCE),"/content/Tournament.py"),flush=True)
    tree=ast.parse((HERE/"Launch.py").read_text())
    setup=next(ast.literal_eval(n.value) for n in tree.body
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="setup" for t in n.targets))
    setup+="\nfrom huggingface_hub import HfApi\nassert HfApi().model_info('Qwen/Qwen3-4B-Instruct-2507').sha == "+repr(rev)+"\n"
    job("setup",setup,rev,deadline,initial)
    for part in PARTS:
        if found[part]:continue
        payload="import subprocess,sys\nfrom huggingface_hub import HfApi\nassert HfApi().model_info('Qwen/Qwen3-4B-Instruct-2507').sha == "+repr(rev)+"\nsubprocess.run([sys.executable,'-u','/content/Tournament.py','run','--model','qwen4','--part',"+repr(part)+"],check=True)\n"
        job(part,payload,rev,deadline,initial)
        recover(part,rev)
    print("V53_MODEL_COMPLETE qwen4",flush=True)

if __name__=="__main__":main()
