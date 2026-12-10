"""Grade text-only reasoning; never execute generated code or tool calls."""
import argparse, json, re, time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parent

def load_rows(split):
    return [json.loads(x) for x in (ROOT/f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]

def grade(text, expected):
    matches=re.findall(r"(?im)^\s*Answer:\s*([^\n]+)\s*$",text)
    return bool(matches) and matches[-1].strip().rstrip(".").casefold()==expected.casefold()

def pick(rows,n):
    by={}
    for row in rows:
        by.setdefault(row["category"],[]).append(row)
    selected=[]
    for i in range(n):
        for key in sorted(by):
            if i<len(by[key]): selected.append(by[key][i])
    return selected

def report(results):
    scores={}
    for row in results:
        group=scores.setdefault(row["category"],{"correct":0,"total":0,"errors":0})
        group["total"]+=1
        group["correct"]+=int(row["correct"])
        group["errors"]+=int(bool(row.get("error")))
    return {"correct":sum(int(x["correct"]) for x in results),"total":len(results),"categories":scores,"results":results}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--per-category",type=int,default=1)
    p.add_argument("--model",default="jarvis-model")
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.output.exists(): raise SystemExit("Output already exists.")
    results=[]
    for row in pick(load_rows("test"),args.per_category):
        t=time.perf_counter()
        item={"id":row["id"],"category":row["category"],"expected":row["expected"]}
        try:
            body={"model":args.model,"messages":row["messages"][:2],"stream":False,"think":False,"options":{"temperature":0,"num_predict":384}}
            req=Request("http://127.0.0.1:11434/api/chat",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
            with urlopen(req,timeout=45) as response:
                obj=json.load(response)
            text=obj["message"]["content"]
            item.update(answer=text,correct=grade(text,row["expected"]))
        except Exception as e:
            item.update(correct=False,error=f"{type(e).__name__}: {e}")
        item["seconds"]=round(time.perf_counter()-t,3)
        results.append(item)
        print(item["id"],"PASS" if item["correct"] else "FAIL",item["seconds"],flush=True)
    summary=report(results)
    args.output.write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Score",summary["correct"],"/",summary["total"],flush=True)

if __name__=="__main__":main()
