#!/usr/bin/env bash
set -euo pipefail
cd "/mnt/d/spideyy/Automation and Agents/Jarvis/training"
CLI="$HOME/.local/bin/colab"
S=jarvis-v5-pilot
LOCAL=/mnt/c/Users/GOD/Downloads
ROOT=/content/jarvis_v5_pilot
LOG=V5_Assistant_Pilot.log
exec > >(tee -a "$LOG") 2>&1
python3 -u V5_Assistant_Pilot.py check
test ! -e "$LOCAL/jarvis_v5_pilot.zip"
"$CLI" sessions
"$CLI" new -s "$S" --gpu T4
status=$("$CLI" status -s "$S")
echo "$status"
grep -q 'Hardware: T4' <<< "$status"
grep -q 'Status: IDLE' <<< "$status"
rid=$(sed -n 's/^\[jarvis-v5-pilot\] \([^ ]*\).*/\1/p' <<< "$status")
test -n "$rid"
same() {
  local status
  status=$("$CLI" status -s "$S")
  grep -Fq "$rid" <<< "$status"
  grep -q 'Status: IDLE' <<< "$status"
}
python3 colab_transfer.py upload --session "$S" --local "$LOCAL/jarvis_v4_warmup.zip" --remote /content/jarvis_v4_warmup.zip --sha256 912e7026c0df3b01d2cf30dec05f8d519a5ad7b540ec98c81301585784fcabf6
same
"$CLI" upload -s "$S" V5_Assistant_Pilot.py /content/V5_Assistant_Pilot.py
echo 'import subprocess,sys; r=subprocess.run([sys.executable,"-m","pip","install","-q","transformers==4.55.4","peft==0.17.1","accelerate==1.10.1"],capture_output=True,text=True); print(r.stdout,r.stderr); r.check_returncode(); print("V5_DEPS_READY")' | "$CLI" exec -s "$S" --timeout 600 | tee /tmp/jarvis-v5-deps.log
grep -q '^V5_DEPS_READY' /tmp/jarvis-v5-deps.log
same
echo 'import runpy,sys; sys.argv=["/content/V5_Assistant_Pilot.py","gpu","--archive","/content/jarvis_v4_warmup.zip"]; _=runpy.run_path(sys.argv[0],run_name="__main__")' | "$CLI" exec -s "$S" --timeout 3600 | tee /tmp/jarvis-v5-run.log
grep -q '^V5_PILOT_COMPLETE' /tmp/jarvis-v5-run.log
same
echo 'import runpy,sys; sys.argv=["/content/V5_Assistant_Pilot.py","package"]; _=runpy.run_path(sys.argv[0],run_name="__main__")' | "$CLI" exec -s "$S" --timeout 300 | tee /tmp/jarvis-v5-package.log
hash=$(sed -n 's/^V5_ARCHIVE \/content\/jarvis_v5_pilot.zip \([a-f0-9]\{64\}\)$/\1/p' /tmp/jarvis-v5-package.log)
[[ "$hash" =~ ^[a-f0-9]{64}$ ]]
same
python3 colab_transfer.py download --session "$S" --remote /content/jarvis_v5_pilot.zip --local "$LOCAL/jarvis_v5_pilot.zip" --sha256 "$hash"
echo "$hash  $LOCAL/jarvis_v5_pilot.zip" | sha256sum -c -
python3 -m zipfile -t "$LOCAL/jarvis_v5_pilot.zip"
same
"$CLI" stop -s "$S"
"$CLI" usage
echo V5_BACKUP_VERIFIED_GPU_STOP_REQUESTED
