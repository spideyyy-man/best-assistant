"""Local durable checkpoint dry run; does not touch any existing model."""
import hashlib, json, os, pathlib, tempfile

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def durable_write(p,data):
    tmp=p.with_name(p.name+".tmp")
    with tmp.open("wb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)
def publish(root,step,weights):
    stage=root/f"stage_{step:04d}"
    stage.mkdir(exist_ok=False)
    file=stage/"weights.bin"
    durable_write(file,weights)
    meta={"step":step,"size":file.stat().st_size,"sha256":digest(file)}
    durable_write(stage/"manifest.json",json.dumps(meta).encode())
    return stage
def valid(stage):
    try:
        m=json.loads((stage/"manifest.json").read_text())
        f=stage/"weights.bin"
        return f.stat().st_size==m["size"] and digest(f)==m["sha256"]
    except (OSError,ValueError,KeyError,TypeError):return False
def recover(root):
    for stage in sorted(root.glob("stage_*"),reverse=True):
        if valid(stage):return stage
    raise RuntimeError("No verified checkpoint")
def main():
    root=pathlib.Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="checkpoint_test_",dir=root) as tmp:
        p=pathlib.Path(tmp)
        a=publish(p,1,b"a"*8*1024*1024)
        b=publish(p,2,b"b"*8*1024*1024)
        assert recover(p)==b
        partial=p/"stage_0003";partial.mkdir()
        durable_write(partial/"weights.bin",b"incomplete")
        assert recover(p)==b
        with (b/"weights.bin").open("r+b") as f:
            f.write(b"X");f.flush();os.fsync(f.fileno())
        assert not valid(b) and recover(p)==a
        print("CHECKPOINT_LOCAL_DRY_RUN_PASS")
        print("Verified newest selection, incomplete checkpoint rejection, corruption fallback.")
    print("TEMPORARY_TEST_FILES_CLEANED")
if __name__=="__main__":main()
