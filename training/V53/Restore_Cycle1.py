"""Read-only audit and optional reconstruction of JARVIS Cycle 1.
Run check locally; run restore on a GPU only after transferring the verified archive.
"""
import argparse
import hashlib
import json
import pathlib
import struct
import tempfile
import zipfile

BASE = "Qwen/Qwen3-4B-Instruct-2507"
REVISION = "f5d253c7173262c9fbfd68aee1eda21bdc375fb5"
ARCHIVE_SHA = "e76323cd53efacdfEA308AC5C4306E420ED0433393925BF1C4DEDAA2C0403E08".lower()
ADAPTER = "cycle_1/checkpoints/checkpoint-00100/adapter/"
SELECTION = "cycle_1/selected_channels.json"

def audit(path):
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    assert actual == ARCHIVE_SHA, ("Archive checksum mismatch", actual)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        cfg = json.loads(z.read("config.json"))
        done = json.loads(z.read("cycle_1/completed.json"))
        comparison = json.loads(z.read("final_comparison.json"))
        selection = json.loads(z.read(SELECTION))
        ac = json.loads(z.read(ADAPTER + "adapter_config.json"))
        assert cfg["base"] == BASE and cfg["revision"] == REVISION
        assert done["parameters"] == 3173121536 and done["width"] == 6656
        assert ac["base_model_name_or_path"] == BASE and ac["r"] == 16
        assert isinstance(selection, list) and selection
        for row in selection:
            assert len(row) == 6656 and len(set(row)) == 6656
            assert all(isinstance(i, int) and i >= 0 for i in row)
        with z.open(ADAPTER + "adapter_model.safetensors") as f:
            size = struct.unpack("<Q", f.read(8))[0]
            assert 0 < size < 10_000_000
            header = json.loads(f.read(size))
        tensors = {k:v for k,v in header.items() if k != "__metadata__"}
        assert tensors and all("shape" in v and "data_offsets" in v for v in tensors.values())
        expected_bytes = z.getinfo(ADAPTER + "adapter_model.safetensors").file_size
        assert max(v["data_offsets"][1] for v in tensors.values()) + size + 8 == expected_bytes
    report = dict(base=BASE, revision=REVISION, archive_sha256=actual,
                  parameters=done["parameters"], layers=len(selection),
                  selected_width=6656, adapter_tensors=len(tensors),
                  prior_comparison=comparison)
    print(json.dumps(report, indent=2), flush=True)
    print("CYCLE1_ARCHIVE_PREFLIGHT_PASS", flush=True)
    return selection

def restore(path, output, selection):
    import torch
    from torch import nn
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    assert torch.cuda.is_available()
    assert not output.exists(), "Refusing to overwrite existing output"
    model = AutoModelForCausalLM.from_pretrained(
        BASE, revision=REVISION, torch_dtype=torch.float16,
        device_map={"":0}, trust_remote_code=False, use_safetensors=True)
    count = lambda m: sum(p.numel() for p in m.parameters())
    assert count(model) == 4022468096
    assert len(selection) == len(model.model.layers)
    for layer, indices in zip(model.model.layers, selection):
        mlp = layer.mlp
        assert max(indices) < mlp.intermediate_size
        idx = torch.tensor(indices, device=mlp.gate_proj.weight.device)
        for name, axis in (("gate_proj",0),("up_proj",0),("down_proj",1)):
            original = getattr(mlp, name)
            assert original.bias is None
            w = original.weight.detach().index_select(axis, idx).contiguous()
            new = nn.Linear(w.shape[1],w.shape[0],bias=False,device="meta",dtype=w.dtype)
            new.weight = nn.Parameter(w, requires_grad=False)
            setattr(mlp,name,new)
        mlp.intermediate_size = 6656
    model.config.intermediate_size = 6656
    assert count(model) == 3173121536
    with tempfile.TemporaryDirectory() as tmp:
        adapter = pathlib.Path(tmp)
        with zipfile.ZipFile(path) as z:
            for name in ("adapter_config.json","adapter_model.safetensors"):
                (adapter/name).write_bytes(z.read(ADAPTER+name))
        model = PeftModel.from_pretrained(model, str(adapter), is_trainable=False)
        model = model.merge_and_unload(safe_merge=True)
    assert count(model) == 3173121536
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION, trust_remote_code=False)
    model.eval()
    inputs = tokenizer.apply_chat_template(
        [{"role":"user","content":"What is 2 + 2? Reply briefly."}],
        tokenize=True, add_generation_prompt=True, return_tensors="pt").to("cuda")
    with torch.inference_mode():
        response = model.generate(inputs, max_new_tokens=16, do_sample=False)
    print("SMOKE_RESPONSE:", tokenizer.decode(response[0,inputs.shape[1]:], skip_special_tokens=True))
    model.save_pretrained(output, safe_serialization=True)
    tokenizer.save_pretrained(output)
    print("CYCLE1_RESTORE_PASS", flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode",choices=["check","restore"])
    p.add_argument("--archive",type=pathlib.Path,required=True)
    p.add_argument("--output",type=pathlib.Path)
    a = p.parse_args()
    if a.mode == "restore" and a.output is None:
        p.error("restore requires --output")
    selection = audit(a.archive)
    if a.mode == "restore":
        restore(a.archive, a.output, selection)
