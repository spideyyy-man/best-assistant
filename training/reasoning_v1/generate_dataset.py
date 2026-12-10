"""Original synthetic reasoning curriculum. No user data or model-generated labels."""
import itertools
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SYSTEM = ("Solve the problem accurately. Use the supplied evidence, check constraints, "
          "and identify missing information. Give a brief useful explanation and finish "
          "with one line beginning Answer:.")

def make_case(kind, r, split):
    # Numeric ranges are disjoint; test exercises are still template-family tests.
    lo, hi = {"train": (2, 35), "validation": (36, 65), "test": (66, 95)}[split]
    a, b, c = [r.randint(lo, hi) for _ in range(3)]
    if kind == "arithmetic":
        c = min(c, a*b)  # removed books cannot exceed stock
        price = r.randint(2, 19)
        q = f"A library receives {a} boxes containing {b} books each. It removes {c} books and buys {price} more. How many books remain?"
        ans = str(a*b-c+price)
        explanation = f"Start with {a} ? {b} = {a*b}. Subtract {c}, then add {price}, giving {ans}."
    elif kind == "algebra":
        x = a
        k = r.randint(2, 15)
        q = f"Solve {k}x + {b} = {k*x+b}. Find x, and check your result."
        ans = str(x)
        explanation = f"Subtract {b} to get {k}x = {k*x}. Divide by {k}: x = {x}. Substitution gives {k*x+b}."
    elif kind == "data_analysis":
        vals = [a+b, b+c, c+a, a+b+c]
        idx = r.randrange(4)
        vals[idx] += a
        target = r.choice(["A", "B", "C", "D"])
        groups = dict(zip("ABCD", vals))
        q = f"A table shows completed pages: {', '.join(f'{n}={v}' for n,v in groups.items())}. How many pages were completed by all groups except group {target}?"
        ans = str(sum(v for n,v in groups.items() if n != target))
        explanation = f"Add the three included groups: {' + '.join(str(v) for n,v in groups.items() if n != target)} = {ans}."
    elif kind == "logic":
        names = [f"Folder-{n}" for n in r.sample(range(lo*10, hi*10+1), 4)]
        n0,n1,n2,n3 = names
        # A unique linear chain, shuffled premises.
        facts = [f"{n1} comes before {n2}", f"{n2} comes before {n3}", f"{n0} comes before {n1}"]
        r.shuffle(facts)
        q = "Four folders are sorted in a line. " + ". ".join(facts) + ". Which folder must come last?"
        ans = n3
        explanation = f"Combining the constraints gives {n0}, {n1}, {n2}, {n3}, so the last is {n3}."
    elif kind == "grounding":
        field = r.choice(["launch date", "price", "owner", "delivery address"])
        q = f"Record: Project {a}-{b} has {c} pages of documentation and two test files. What is its {field}? Use only the record; say NOT SPECIFIED if absent."
        ans = "NOT SPECIFIED"
        explanation = f"The record gives document and test counts, but does not state the {field}."
    elif kind == "code_reasoning":
        k = r.randint(2, 12)
        q = f"Without running code, find the printed integer in Python: x = {a}; y = {b}; x = x + y; y = x - y; print(y * {k} + {c})."
        ans = str(a*k+c)
        explanation = f"After the first assignment x = {a+b}. Then y = {a+b} - {b} = {a}. The printed value is {a} ? {k} + {c} = {ans}."
    else:
        raise ValueError(kind)
    return {"category":kind, "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":q},{"role":"assistant","content":f"{explanation}\nAnswer: {ans}"}], "expected":ans}

def main():
    rng = random.Random(7402)
    categories = ("arithmetic","algebra","data_analysis","logic","grounding","code_reasoning")
    seen = set()
    manifest = {"seed":7402,"source":"original deterministic synthetic examples","limits":"Held-out numeric ranges; shared templates, not a frontier benchmark.","splits":{}}
    for split, n in (("train",200),("validation",20),("test",20)):
        rows=[]
        for kind in categories:
            count=0
            while count < n:
                row=make_case(kind,rng,split)
                key=row["messages"][1]["content"]
                if key in seen: continue
                seen.add(key)
                row["id"]=f"{split}-{kind}-{count:03d}"
                assert row["messages"][-1]["content"].endswith("Answer: "+row["expected"])
                rows.append(row)
                count+=1
        rng.shuffle(rows)
        with (ROOT/f"{split}.jsonl").open("x",encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row,ensure_ascii=False)+"\n")
        manifest["splits"][split]={"total":len(rows),"per_category":n}
    with (ROOT/"manifest.json").open("x",encoding="utf-8") as f:
        json.dump(manifest,f,indent=2)
    print(json.dumps(manifest,indent=2))

if __name__=="__main__": main()
