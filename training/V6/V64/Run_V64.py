"""V6 GPU pilot: bounded session, dummy transfer gate, local result recovery."""
import hashlib,json,os,pathlib,re,subprocess,tempfile,time,zipfile
HERE=pathlib.Path(__file__).resolve().parent
CLI=str(pathlib.Path.home()/".local/bin/colab")
SESSION="jarvis-v64"
def call(*args,code=None,timeout=90):
    r=subprocess.run([CLI,*args],input=code,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
    if r.returncode:raise RuntimeError(r.stdout[-4000:])
    return r.stdout
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def balance():
    s=call("usage",timeout=35)
    m=re.search(r"Current balance:\s*([\d.]+)",s)
    if not m:raise RuntimeError(s)
    return float(m.group(1))
def remote(code):return call("exec","-s",SESSION,"--timeout","45",code=code,timeout=65)
def main():
    subprocess.run(["python3",str(HERE/"Assistant_Pilot.py"),"check"],check=True)
    s=call("sessions",timeout=35)
    if "No active sessions found" not in s:raise RuntimeError("Active Colab session exists; refusing duplicate allocation: "+s)
    initial=balance()
    print("INITIAL_CU",initial,flush=True)
    out=HERE/"runs"/time.strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True,exist_ok=False)
    allocated=False
    try:
        print(call("new","-s",SESSION,"--gpu","T4",timeout=120),flush=True)
        allocated=True
        status=call("status","-s",SESSION,timeout=35)
        assert "Hardware: T4" in status,status
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            a=pathlib.Path(tmp)/"probe.bin";b=pathlib.Path(tmp)/"return.bin"
            a.write_bytes(os.urandom(16*1024*1024))
            print(call("upload","-s",SESSION,str(a),"/content/v6_probe.bin"),flush=True)
            print(call("download","-s",SESSION,"/content/v6_probe.bin",str(b)),flush=True)
            assert a.stat().st_size==b.stat().st_size and sha(a)==sha(b)
            print("V6_REMOTE_TRANSFER_PASS 16 MiB",flush=True)
        print(call("upload","-s",SESSION,str(HERE/"Assistant_Pilot.py"),"/content/Assistant_Pilot.py"),flush=True)
        payload="""import pathlib,subprocess,sys,shutil,hashlib
d=pathlib.Path('/content/v64_pilot')
subprocess.run([sys.executable,'-m','pip','install','-q','transformers==4.55.4','accelerate==1.10.1'],check=True)
subprocess.run([sys.executable,'-u','/content/Assistant_Pilot.py','evaluate','--out',str(d/'results')],check=True)
p=pathlib.Path(shutil.make_archive(str(d/'report'),'zip',d/'results'))
(d/'report.sha256').write_text(hashlib.sha256(p.read_bytes()).hexdigest())
"""
        worker="""import pathlib,subprocess,sys
d=pathlib.Path(__file__).parent
with (d/'job.log').open('w') as f:
    r=subprocess.run([sys.executable,'-u',str(d/'payload.py')],stdout=f,stderr=subprocess.STDOUT)
(d/'exit.tmp').write_text(str(r.returncode))
(d/'exit.tmp').replace(d/'exit')
"""
        query=f"""
import pathlib,subprocess,sys
d=pathlib.Path('/content/v64_pilot')
if not d.exists():
    d.mkdir()
    (d/'payload.py').write_text({payload!r})
    (d/'worker.py').write_text({worker!r})
    subprocess.Popen([sys.executable,str(d/'worker.py')],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
if (d/'exit').exists():
    print('V6_EXIT', (d/'exit').read_text())
    if (d/'report.sha256').exists():print('REPORT_SHA', (d/'report.sha256').read_text())
else:print('V6_RUNNING')
if (d/'job.log').exists():print((d/'job.log').read_text(errors='replace')[-1800:])
"""
        end=time.monotonic()+2700;errors=0
        while time.monotonic()<end:
            if initial-balance()>=2:raise RuntimeError("Soft compute guard reached")
            try:s=remote(query);errors=0
            except (RuntimeError,subprocess.TimeoutExpired) as e:
                errors+=1;print("RETRY",errors,str(e)[-300:],flush=True)
                if errors>=3:raise
                time.sleep(10);continue
            print(s[-2300:],flush=True)
            if "V6_EXIT 0" in s:
                m=re.search(r"REPORT_SHA\s+([0-9a-f]{64})",s);assert m
                p=out/"report.zip"
                print(call("download","-s",SESSION,"/content/v64_pilot/report.zip",str(p)),flush=True)
                assert sha(p)==m.group(1)
                with zipfile.ZipFile(p) as z:
                    assert z.testzip() is None
                    summary=json.loads(z.read("summary.json"))
                    assert summary["count"]==240
                    manifest=json.loads(z.read("manifest.json"))
                    assert manifest["source_sha"]==sha(HERE/"Assistant_Pilot.py")
                print("V6_PILOT_REPORT_VERIFIED",p,flush=True)
                print(json.dumps(summary,indent=2),flush=True);return
            if "V6_EXIT" in s:raise RuntimeError("Remote pilot failed")
            time.sleep(15)
        raise RuntimeError("Pilot monitoring deadline reached")
    finally:
        if allocated:
            try:print("SESSION_STOP:",call("stop","-s",SESSION,timeout=60),flush=True)
            except Exception as e:print("SESSION_STOP_UNCONFIRMED",str(e)[-300:],flush=True)
if __name__=="__main__":main()
