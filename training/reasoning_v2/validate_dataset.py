from pathlib import Path
import json,re,itertools,zipfile,hashlib,sys
root=Path(__file__).resolve().parent
from evaluate import grade,format_grade,report,load_rows
seen=set();counts={};verified=0
for split,total in (("train",6000),("validation",600),("test",600)):
    rows=load_rows(split);assert len(rows)==total;counts[split]={}
    for row in rows:
        q=row["messages"][1]["content"];k=row["category"];n=list(map(int,re.findall(r"\d+",q)));a=row["expected"]
        assert q not in seen and row["messages"][-1]["content"].endswith("Answer: "+a)
        seen.add(q);counts[split][k]=counts[split].get(k,0)+1
        assert row["family"]==("heldout" if split=="test" else "development")
        if k=="arithmetic":
            if q.startswith("A library"):x,y,z,m,d=n;v=x*y-z*m+d;assert z*m<=x*y
            elif q.startswith("Compute"):x,y,m,z=n;v=(x+y)*m-z
            elif q.startswith("There are"):x,y,z,d=n;v=x*y+z-d
            else:x,m,z=n;assert x%m==0;v=x//m+z
        elif k=="algebra":
            rhs=int(re.search(r"=(-?\d+)",q)[1])
            if "(" in q:m,b,c,_=n;v=(rhs+c)//m-b;assert m*(v+b)-c==rhs
            elif q.startswith("Solve x/"):m,b,_=n;v=(rhs-b)*m
            else:m,b,_=n;sign=1 if "+" in q.split("=")[0] else -1;v=(rhs-sign*b)//m;assert m*v+sign*b==rhs
        elif k=="code_reasoning":
            if q.startswith("What integer"):x,y,z,d,mod,zero,m=n;assert mod==2 and zero==0;v=sum(i for i in (x,y,z,d) if i%2==0)-m
            elif q.startswith("Trace"):x,y,m,z=n;v=x*m+z
            elif q.startswith("Python code"):x,m,z=n;v=x+sum(i*z for i in range(m))
            else:x,y,z,i,d,j,l=n;assert i==j==l==1;v=y+d
        elif k=="data_analysis":
            if q.startswith("Dataset"):x,tx,y,ty=n;v=tx+ty-x-y
            elif q.startswith("Rows"):v=sum(x for key,x in zip("ABCD",n) if key!=re.search(r"except ([ABCD])",q)[1])
            elif q.startswith("Two periods"):x,y,z=n;v=x+y-z;assert v>=0
            else:v=sorted(n)[2]
        elif k=="logic":
            facts=[(y,x) if verb=="is after" else (x,y) for x,verb,y in re.findall(r"(F\d+) (precedes|is before|is after) (F\d+)",q)]
            labels=set(itertools.chain.from_iterable(facts))
            valid=[o for o in itertools.permutations(labels) if all(o.index(x)<o.index(y) for x,y in facts)]
            assert len(valid)==1,(q,valid)
            v=valid[0][2 if "third" in q else 1 if "second" in q else 0 if "first" in q else -1]
        elif k=="grounding":v=n[1] if "Which budget is approved" in q else "NOT SPECIFIED"
        elif k=="verification":
            if q.startswith("A student"):x,m,b,wrong=n;v=x*m+b
            elif q.startswith("Check"):x,b,m,wrong=n;v=(x+b)*m
            elif q.startswith("A draft says"):x,y,z,wrong=n;v=x+y+z
            else:x,m,b,wrong=n;v=x//m+b
            assert v!=wrong
        elif k=="planning":v="WAITING" if "approval is pending" in q else "CHECK" if "check is pending" in q else "REVIEW" if "unknown outcome" in q else "DONE"
        elif k=="tool_selection":v="count_words" if "word count" in q else "calculate" if "exact value" in q else "summarize" if "summary of text" in q else "sort_items"
        else:v=min(n[1:]) if "smaller" in q else max(n[1:]) if "larger" in q else 3 if "their count" in q else n[2]
        assert str(v)==a,(row["id"],q,v,a)
        verified+=1
    assert len(counts[split])==10 and all(v==total//10 for v in counts[split].values())
for txt,exp,want in [("Answer: 5855 books remain.","5855",True),("Answer: 6,109 books remain.","6109",True),("Answer: 660","582",False),("Answer: 745 + 1","745",False),("Answer: 745 or 746","745",False),("No final answer","745",False),("Answer: NOT SPECIFIED","NOT SPECIFIED",True)]:
    assert grade(txt,exp)==want
assert not format_grade("Answer: 5855 books remain.","5855")
summary={"verified_rows":verified,"unique_prompts":len(seen),"split_counts":counts,"grader_regressions":"passed","dataset_sha256":{s:hashlib.sha256((root/f"{s}.jsonl").read_bytes()).hexdigest() for s in counts}}
(root/"validation_report.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
print(json.dumps(summary,indent=2))
