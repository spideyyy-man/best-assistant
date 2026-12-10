"""WSL launcher. Requires user's existing colab_transfer.py and authenticated CLI.
No automatic allocation; only the specifically named, already-created session.
Verified local stage backups before the next remote training segment.
"""
import argparse, hashlib, json, os, pathlib, re, subprocess, sys, time, zipfile
import V52_Assistant_Lab as lab
P=pathlib.Path
HERE=P(__file__).resolve().parent
CLI=P.home()/'.local/bin/colab'
DEFAULT_DOWNLOAD=P('/mnt/c/Users/GOD/Downloads')
REMOTE='/content/jarvis_v52'
SESSION='jarvis-v52'

def cmd(args,timeout=120,code=None):
    args=[str(a) for a in args];print('RUN', ' '.join(args),flush=True)
    # Capture and forward remote output so CLI failures are not silently swallowed.
    import threading
    lines=[]
    p=subprocess.Popen(args,stdin=subprocess.PIPE if code is not None else None,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,errors='replace')
    def collect():
        for line in p.stdout:
            lines.append(line);print(line,end='',flush=True)
    t=threading.Thread(target=collect,daemon=True);t.start()
    try:
        if code is not None:
            try:p.stdin.write(code);p.stdin.close()
            except BrokenPipeError:pass
        rc=p.wait(timeout=timeout)
    except (subprocess.TimeoutExpired,KeyboardInterrupt):
        p.terminate()
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()
        raise
    finally:t.join(10)
    if rc:raise subprocess.CalledProcessError(rc,args)
    return ''.join(lines)

def remote(code,marker,timeout=180):
    out=cmd([CLI,'exec','-s',SESSION,'--timeout',str(timeout)],timeout+90,code+'\n')
    assert any(x.startswith(marker) for x in out.splitlines()),f'Missing remote marker {marker}: inspect the log'
    return out

def status():
    s=cmd([CLI,'status','-s',SESSION]);m=re.search(r'^\['+SESSION+r'\]\s+(\S+)\s+\|.*Hardware: T4\s+\|.*Status: IDLE',s,re.M)
    assert m,'An existing IDLE T4 session named jarvis-v52 is required; do not create a second GPU.'
    return m.group(1)
def usage():
    s=cmd([CLI,'usage']);m=re.search(r'Current balance:\s*([\d.]+)\s*compute units',s);assert m,'Cannot verify compute balance';return float(m.group(1))

def readmanifest(z):
    with zipfile.ZipFile(z) as f:
        assert f.testzip() is None,'Corrupt local ZIP';return json.loads(f.read('manifest.json')),set(f.namelist())

def verify_stage(p,stage,previous,code,dataset):
    m,names=readmanifest(p)
    assert m['stage']==stage and m['input_sha256']==previous and m['code_sha256']==code and m['dataset_fingerprints']==dataset
    assert {'adapter/adapter_model.safetensors','adapter/adapter_config.json','loss.json'}.issubset(names)
    return lab.sha(p)

def verify_report(p,previous,code,dataset):
    m,names=readmanifest(p)
    assert m['kind']=='final_evaluation' and m['stage']==lab.STAGES and m['input_sha256']==previous and m['code_sha256']==code and m['dataset_fingerprints']==dataset
    assert {'summary.json','v52_test.json','v52_transfer.json'}.issubset(names)
    return lab.sha(p)

def main(a):
    v4=a.downloads/'jarvis_v4_warmup.zip';local=a.downloads/'jarvis_v52_checkpoints';local.mkdir(parents=True,exist_ok=True)
    helper=a.transfer.resolve();script=HERE/'V52_Assistant_Lab.py';assert helper.is_file(),f'Missing existing transfer helper: {helper}'
    lab.verify_zip(v4,lab.V4_SHA);_,audit=lab.audit();dataset=audit['fingerprints'];code=lab.sha(script)
    print('V52_LOCAL_PREFLIGHT',audit,flush=True)
    # A local lock prevents two launcher instances racing on the same output files.
    lock=local/'launcher.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise SystemExit(f'Launcher lock exists: {lock}. Confirm no launcher is running before removing a stale lock.')
    os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:
        previous=lab.V4_SHA;last=0;source=v4
        for i in range(1,lab.STAGES+1):
            p=local/f'stage_{i:02d}.zip'
            if not p.exists():break
            previous=verify_stage(p,i,previous,code,dataset);last=i;source=p
            print('V52_LOCAL_CHECKPOINT_VERIFIED',i,previous,flush=True)
        assert not any((local/f'stage_{i:02d}.zip').exists() for i in range(last+1,lab.STAGES+1)),'Checkpoint chain gap; inspect local backups'
        report=local/'evaluation.zip'
        if report.exists():
            assert last==lab.STAGES;verify_report(report,previous,code,dataset);print('V52_ALREADY_COMPLETE',report,flush=True);print('Check colab sessions; if the dedicated session is still idle, stop it manually.',flush=True);return
        runtime=status();balance=usage()
        def same():assert status()==runtime,'Session changed; stop and inspect before continuing'
        # Fixed per invocation spending guard; reports can lag, so this is not a hard cap.
        def budget_ok():
            spent=max(0,balance-usage());print('V52_SESSION_BALANCE_DECREASE',spent,flush=True);return spent<a.budget_cu
        def stop_after_backup():
            same();cmd([CLI,'stop','-s',SESSION]);cmd([CLI,'usage']);print('V52_GPU_STOP_REQUESTED',flush=True)
        remote(f"from pathlib import Path; Path({REMOTE!r}).mkdir(parents=True,exist_ok=True); print('V52_REMOTE_READY')",'V52_REMOTE_READY')
        def presence(path,h):
            o=remote(f"from pathlib import Path; import hashlib; p=Path({path!r}); print('V52_FILE '+(hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'MISSING'))",'V52_FILE ')
            value=re.findall(r'^V52_FILE (\S+)$',o,re.M)[-1];assert value in ('MISSING',h),f'Remote file differs: {path}';return value!='MISSING'
        def upload(p,dest,h,chunk=True):
            same()
            if presence(dest,h):return
            if chunk:cmd([sys.executable,helper,'upload','--session',SESSION,'--local',p,'--remote',dest,'--sha256',h],1800)
            else:cmd([CLI,'upload','-s',SESSION,p,dest],180)
            assert presence(dest,h)
        v4_remote=REMOTE+'/v4.zip';script_remote=REMOTE+'/V52_Assistant_Lab.py'
        upload(v4,v4_remote,lab.V4_SHA);upload(script,script_remote,code,False)
        if last:source_remote=REMOTE+f'/stage_{last:02d}.zip';upload(source,source_remote,previous)
        else:source_remote=v4_remote
        remote("import subprocess,sys; r=subprocess.run([sys.executable,'-m','pip','install','-q','transformers==4.55.4','peft==0.17.1','accelerate==1.10.1'],capture_output=True,text=True); print(r.stdout,r.stderr); r.check_returncode(); print('V52_DEPS_READY')",'V52_DEPS_READY',600)
        def run_or_recover(kind,stage,src,expected,dest):
            same()
            # Read completed remote archive first; recovery does not rerun training.
            o=remote(f"from pathlib import Path; import hashlib; p=Path({dest!r}); print('V52_REMOTE_ARCHIVE '+(hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'MISSING'))",'V52_REMOTE_ARCHIVE ')
            h=re.findall(r'^V52_REMOTE_ARCHIVE (\S+)$',o,re.M)[-1]
            if h=='MISSING':
                if a.retry_incomplete:
                    remote(f"from pathlib import Path; import time; p=Path({dest!r}); assert not p.exists(); stale=[p.parent/(p.stem+'_work'),p.with_suffix('.partial.zip')]; stamp=str(time.time_ns()); [(x.rename(x.with_name(x.name+'.failed-'+stamp))) for x in stale if x.exists()]; print('V52_INCOMPLETE_PRESERVED')",'V52_INCOMPLETE_PRESERVED')
                args=[script_remote,kind,'--source',src,'--sha256',expected,'--v4',v4_remote,'--output',dest]
                if kind=='stage':args+=['--stage',str(stage)]
                # Fresh subprocess: avoids stale imported packages and releases GPU memory on exit.
                snippet=f"import subprocess,sys,os; env=dict(os.environ,USE_TF='0',HF_HUB_DISABLE_TELEMETRY='1'); p=subprocess.Popen([sys.executable,'-u']+{args!r},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=env); [print(line,end='',flush=True) for line in p.stdout]; rc=p.wait(); assert rc==0, 'Remote stage failed'; print('V52_REMOTE_STAGE_OK')"
                o=remote(snippet,'V52_REMOTE_STAGE_OK',1800)
                match=re.findall(r'^V52_ARCHIVE '+re.escape(dest)+r' ([a-f0-9]{64})$',o,re.M);assert len(match)==1,'Archive marker missing';h=match[0]
            assert re.fullmatch('[a-f0-9]{64}',h);same();return h
        def download(dest,p,h):
            # If interrupted, keep remote archive and previous verified local backups; rerun launcher.
            assert not p.exists();cmd([sys.executable,helper,'download','--session',SESSION,'--remote',dest,'--local',p,'--sha256',h],1800)
            lab.verify_zip(p,h)
        for stage in range(last+1,min(lab.STAGES,a.max_stage)+1):
            if not budget_ok():print('V52_SOFT_BUDGET_REACHED_BEFORE_STAGE',stage);stop_after_backup();return
            dest=REMOTE+f'/stage_{stage:02d}.zip';p=local/f'stage_{stage:02d}.zip'
            h=run_or_recover('stage',stage,source_remote,previous,dest);download(dest,p,h)
            assert verify_stage(p,stage,previous,code,dataset)==h
            previous=h;source_remote=dest;last=stage;print('V52_BACKUP_VERIFIED',stage,p,h,flush=True)
        if last<lab.STAGES:
            print('V52_PARTIAL_RUN_COMPLETE',last);stop_after_backup();return
        if not budget_ok():print('V52_SOFT_BUDGET_REACHED_BEFORE_FINAL');stop_after_backup();return
        dest=REMOTE+'/evaluation.zip';h=run_or_recover('final',lab.STAGES,source_remote,previous,dest);download(dest,report,h)
        assert verify_report(report,previous,code,dataset)==h
        with zipfile.ZipFile(report) as z:print('V52_REPORT',z.read('summary.json').decode(),flush=True)
        print('V52_FINAL_BACKUP_VERIFIED',report,h,flush=True);stop_after_backup();print('V52_COMPLETE',flush=True)
    finally:lock.unlink(missing_ok=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--downloads',type=P,default=DEFAULT_DOWNLOAD);p.add_argument('--transfer',type=P,default=HERE/'colab_transfer.py');p.add_argument('--max-stage',type=int,choices=range(1,9),default=8);p.add_argument('--budget-cu',type=float,default=5.0);p.add_argument('--retry-incomplete',action='store_true',help='Preserve incomplete remote stage directories under a timestamped name before retrying; never overwrite completed ZIPs');a=p.parse_args();assert a.budget_cu>0;main(a)
