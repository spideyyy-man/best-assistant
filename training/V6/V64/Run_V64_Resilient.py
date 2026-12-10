"""Noninteractive V6.3 launcher with bounded read-only CLI retries.
Original launcher and 2 CU guard are preserved. No retry of allocation or upload.
"""
import os
import subprocess
import time
import Run_V64 as base

READ_ONLY = {"sessions", "usage", "status"}
AUTH_MARKERS = ("enter the authorization code", "no valid default credentials",
                "to authorize colab-cli", "keyring is locked")

def resilient_call(*args, code=None, timeout=90):
    auth = os.environ.get("JARVIS_COLAB_AUTH", "").strip()
    if auth not in ("", "adc"):
        raise ValueError("JARVIS_COLAB_AUTH must be empty or adc")
    command = [base.CLI] + (["--auth=adc"] if auth else []) + list(args)
    attempts = 2 if args[0] in READ_ONLY else 1
    for attempt in range(attempts):
        try:
            result = subprocess.run(command, input=code if code is not None else "",
                                    text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired:
            if attempt + 1 == attempts:
                raise
            print("READ_ONLY_CLI_TIMEOUT_RETRY", args[0], flush=True)
            time.sleep(3)
            continue
        output = result.stdout or ""
        if any(marker in output.lower() for marker in AUTH_MARKERS):
            raise RuntimeError("Colab authorization required; sign in interactively before launch.")
        if result.returncode:
            raise RuntimeError(output[-4000:])
        return output

if __name__ == "__main__":
    base.call = resilient_call
    base.main()
