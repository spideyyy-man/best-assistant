import subprocess
import pathlib
import hashlib
import json
import base64
import zlib
import time

S = "jarvis-v53"
OUT = pathlib.Path(
    "/mnt/c/Users/GOD/Downloads/jarvis_v53_results"
)
OUT.mkdir(parents=True, exist_ok=True)

def cli(*args, code=None):
    r = subprocess.run(
        ["colab", *args],
        input=code, text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=150
    )
    if r.returncode:
        raise RuntimeError(r.stdout[-3000:])
    return r.stdout

def sha(data):
    return hashlib.sha256(data).hexdigest()

source_sha = sha(pathlib.Path("Tournament.py").read_bytes())

status = cli("status", "-s", S)
print(status)
assert "Status: IDLE" in status

for part in ["assistant", "ifeval", "arc_challenge", "hellaswag"]:
    path = OUT / f"qwen15_{part}.json"
    checksum = path.with_suffix(".sha256")

    if path.exists():
        assert sha(path.read_bytes()) == checksum.read_text().strip()
        result = json.loads(path.read_text())
        assert result["source_sha"] == source_sha
        assert result["model"] == "qwen15"
        assert result["part"] == part
        print("ALREADY_VERIFIED:", part, flush=True)
        continue

    code = """
import pathlib, subprocess, sys, json

part = PART
root = pathlib.Path("/content/jarvis_v53_results")
root.mkdir(exist_ok=True)
p = root / f"qwen15_{part}.json"
log = root / f"qwen15_{part}.run.log"

cmd = [sys.executable, "-u", "/content/Tournament.py",
       "run", "--model", "qwen15", "--part", part]

running = False
for proc in pathlib.Path("/proc").glob("[0-9]*/cmdline"):
    try:
        args = proc.read_bytes().decode().split(chr(0))
        if "/content/Tournament.py" in args and part in args:
            running = True
    except (OSError, UnicodeError):
        pass

if running:
    print("V53_RUNNING")
elif p.exists():
    sys.path.insert(0, "/content")
    from Tournament import emit
    emit(json.loads(p.read_text()))
elif log.exists():
    print(log.read_text()[-4000:])
    print("V53_FAILED")
else:
    with log.open("w") as f:
        subprocess.Popen(
            cmd, stdout=f, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True
        )
    print("V53_STARTED")
""".replace("PART", repr(part), 1)

    start = time.monotonic()
    failures = 0

    while time.monotonic() - start < 1200:
        try:
            output = cli(
                "exec", "-s", S, "--timeout", "90",
                code=code
            )
            failures = 0
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            failures += 1
            print("CONNECTION_ERROR:", str(e)[-500:], flush=True)
            if failures >= 3:
                raise
            time.sleep(15)
            continue

        lines = [x.strip() for x in output.splitlines()]

        if "V53_END" in lines:
            headers = [x for x in lines if x.startswith("V53_BEGIN ")]
            assert len(headers) == 1
            _, expected, size = headers[0].split()

            blocks = {}
            for line in lines:
                if line.startswith("V53_BLOCK "):
                    _, i, data = line.split(maxsplit=2)
                    assert int(i) not in blocks
                    blocks[int(i)] = data

            assert sorted(blocks) == list(range(len(blocks)))
            encoded = "".join(blocks[i] for i in sorted(blocks))
            assert len(encoded) == int(size)

            raw = zlib.decompress(
                base64.b64decode(encoded, validate=True)
            )
            assert sha(raw) == expected

            result = json.loads(raw)
            assert result["model"] == "qwen15"
            assert result["part"] == part
            assert result["source_sha"] == source_sha
            assert result["revision"] == "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

            temp = path.with_suffix(".tmp")
            temp.write_bytes(raw)
            temp.replace(path)
            checksum.write_text(expected)

            print("LOCAL_RESULT_VERIFIED:", path, flush=True)
            print("RESULT:", result.get("metrics"), flush=True)
            break

        if "V53_FAILED" in lines:
            raise RuntimeError(output[-4000:])

        assert (
            "V53_RUNNING" in lines or
            "V53_STARTED" in lines
        ), output[-2000:]

        print("BENCHMARK_RUNNING:", part, flush=True)
        time.sleep(15)
    else:
        raise RuntimeError("Benchmark monitoring timed out")

print("V53_QWEN_COMPLETE", flush=True)
