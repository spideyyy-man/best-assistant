import argparse
import base64
import hashlib
import json
import pathlib
import re
import subprocess
import zlib

p = argparse.ArgumentParser()
p.add_argument("--model", default="qwen15",
               choices=["qwen15", "deepseek15", "qwen4"])
p.add_argument("--budget-cu", type=float, default=2)
args = p.parse_args()

S = "jarvis-v53"
CLI = str(pathlib.Path.home() / ".local/bin/colab")
HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path("/mnt/c/Users/GOD/Downloads/jarvis_v53_results")
OUT.mkdir(parents=True, exist_ok=True)

def run(cmd, code=None):
    print("RUN:", " ".join(cmd), flush=True)
    r = subprocess.run(
        cmd, input=code, text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT
    )
    for line in r.stdout.splitlines():
        if not line.strip().startswith("V53_BLOCK "):
            print(line, flush=True)
    r.check_returncode()
    return r.stdout

def remote(code, timeout=1800):
    return run([CLI, "exec", "-s", S,
                "--timeout", str(timeout)], code)

def balance():
    s = run([CLI, "usage"])
    m = re.search(r"Current balance:\s*([\d.]+)", s)
    assert m, "Cannot determine compute balance"
    return float(m.group(1))

def sha(b):
    return hashlib.sha256(b).hexdigest()

source = HERE / "Tournament.py"
source_hash = sha(source.read_bytes())

status = run([CLI, "status", "-s", S])
assert "Status: IDLE" in status
assert "Hardware: T4" in status

initial = balance()

run([CLI, "upload", "-s", S,
     str(source), "/content/Tournament.py"])

setup = '''
import subprocess, sys
packages = [
    "lm_eval[hf]==0.4.9.1",
    "transformers==4.55.4",
    "accelerate==1.10.1",
    "langdetect",
    "immutabledict",
    "nltk>=3.9.1"
]
r = subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q"] + packages,
    capture_output=True, text=True
)
print(r.stdout, r.stderr)
r.check_returncode()

r = subprocess.run(
    [sys.executable, "-m", "pip", "install", "datasets==4.8.3"],
    capture_output=True, text=True
)
print(r.stdout, r.stderr)
r.check_returncode()

code = """
import torch, nltk
assert torch.cuda.is_available()
nltk.download('punkt_tab', quiet=True, raise_on_error=True)
print('GPU:', torch.cuda.get_device_name(0))
from lm_eval.tasks import TaskManager, get_task_dict
manager = TaskManager()
for task in ['ifeval', 'arc_challenge', 'hellaswag']:
    get_task_dict([task], manager)
    print('DATASET_READY:', task)
print('V53_SETUP_OK')
"""
r = subprocess.run(
    [sys.executable, "-c", code],
    capture_output=True, text=True
)
print(r.stdout, r.stderr)
r.check_returncode()
'''

assert "V53_SETUP_OK" in remote(setup, 900)

for part in ["assistant", "ifeval", "arc_challenge", "hellaswag"]:
    path = OUT / f"{args.model}_{part}.json"

    if path.exists():
        checksum = path.with_suffix(".sha256")
        assert checksum.exists()
        assert sha(path.read_bytes()) == checksum.read_text().strip()
        old = json.loads(path.read_text())
        assert old["source_sha"] == source_hash
        assert old["model"] == args.model and old["part"] == part
        print("ALREADY VERIFIED:", part, flush=True)
        continue

    if initial - balance() >= args.budget_cu:
        raise SystemExit("Compute spending guard reached")

    print("EVALUATING:", args.model, part, flush=True)

    cmd = [
        "/content/Tournament.py", "run",
        "--model", args.model, "--part", part
    ]

    code = f"""
import subprocess, sys
r = subprocess.run(
    [sys.executable, "-u"] + {cmd!r},
    capture_output=True, text=True
)
print(r.stderr[-6000:])
print(r.stdout)
r.check_returncode()
"""

    output = remote(code)
    lines = [x.strip() for x in output.splitlines()]
    header = [x for x in lines if x.startswith("V53_BEGIN ")]
    assert len(header) == 1 and "V53_END" in lines

    _, expected, size = header[0].split()
    blocks = {}

    for line in lines:
        if line.startswith("V53_BLOCK "):
            _, index, data = line.split(maxsplit=2)
            index = int(index)
            assert index not in blocks
            blocks[index] = data

    assert sorted(blocks) == list(range(len(blocks)))
    encoded = "".join(blocks[i] for i in sorted(blocks))
    assert len(encoded) == int(size)

    raw = zlib.decompress(base64.b64decode(encoded, validate=True))
    assert sha(raw) == expected

    result = json.loads(raw)
    assert result["model"] == args.model
    assert result["part"] == part
    assert result["source_sha"] == source_hash

    temp = path.with_suffix(".tmp")
    temp.write_bytes(raw)
    temp.replace(path)
    path.with_suffix(".sha256").write_text(expected)

    print("LOCAL_RESULT_VERIFIED:", path, flush=True)
    print("RESULT:", result.get("metrics", result.get("accuracy")))

print("V53_MODEL_COMPLETE", args.model, flush=True)
