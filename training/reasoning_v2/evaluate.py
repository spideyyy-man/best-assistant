"""Separate answer content from exact format. Never execute generated output."""
import json,re,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load_rows(split):
    return [json.loads(x) for x in (ROOT/f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
def extract(text):
    lines=re.findall(r"(?im)^\s*(?:\*\*)?Answer:\s*(.+?)\s*$",text)
    return lines[-1].strip().strip("*").strip() if lines else None
def grade(text,expected):
    val=extract(text)
    if val is None:return False
    if val.rstrip(".").casefold()==expected.casefold():return True
    if re.fullmatch(r"-?\d+",expected):
        match=re.fullmatch(r"(-?[\d,]+)(?:\.0+)?(?:\s+(?:books?|pages?|items?|objects?|units?|groups?|failures?)(?:\s+remain)?)?\.?",val,re.I)
        if match:return int(match[1].replace(",",""))==int(expected)
    return False
def format_grade(text,expected):
    return bool(re.search(r"(?m)^Answer: "+re.escape(expected)+r"\s*\Z",text))
def pick(rows,n):
    groups={}
    for r in rows:groups.setdefault(r["category"],[]).append(r)
    return [groups[k][i] for i in range(n) for k in sorted(groups) if i<len(groups[k])]
def report(results):
    cats={}
    for r in results:
        g=cats.setdefault(r["category"],{"correct":0,"format_correct":0,"total":0})
        g["total"]+=1;g["correct"]+=int(r["correct"]);g["format_correct"]+=int(r.get("format_correct",False))
    return {"correct":sum(x["correct"] for x in results),"format_correct":sum(x.get("format_correct",False) for x in results),"total":len(results),"median_seconds":statistics.median(x["seconds"] for x in results) if results else None,"categories":cats,"results":results}
