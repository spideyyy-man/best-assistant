"""V2: original synthetic problems; disjoint test families, no user data."""
import random, json, itertools, re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SYSTEM="Solve carefully using only the stated facts. Check calculations and constraints. Explain briefly. End with Answer: followed by the requested final value."
CATEGORIES=("arithmetic","algebra","code_reasoning","data_analysis","logic","grounding","verification","planning","tool_selection","instruction_following")
def make(kind,r,held):
    a,b,c,d=[r.randint(12,160) for _ in range(4)]
    n=r.randint(2,12); m=r.randint(2,9); tag=r.randint(100000,999999)
    f=r.randrange(3)
    if kind=="arithmetic":
        if held:
            q=f"A library has {a} shelves of {b} books each. It lends {c} books each day for {m} days, then receives {d}. How many remain?"; c=min(c,(a*b)//m); q=f"A library has {a} shelves of {b} books each. It lends {c} books each day for {m} days, then receives {d}. How many remain?"
            ans=a*b-c*m+d; why=f"{a}*{b} - {c}*{m} + {d} = {ans}."
        elif f==0:
            q=f"Compute ({a}+{b})*{n}-{c}."; ans=(a+b)*n-c; why=f"Sum {a+b}; multiply by {n}, subtract {c}."
        elif f==1:
            q=f"There are {a} cartons of {b} objects each. Add {c} objects and remove {d}. Find the total."; ans=a*b+c-d; why=f"{a}*{b}+{c}-{d}={ans}."
        else:
            q=f"Divide {a*n+b*n} equally among {n} groups, then add {c} to each group's count. What is one group's count?"; ans=a+b+c; why=f"The initial group count is {a+b}; add {c}."
    elif kind=="algebra":
        x=a
        if held:
            q=f"Solve {n}(x+{b})-{c}={n*(x+b)-c}."; ans=x; why=f"Add {c}, divide by {n}, subtract {b}."
        elif f==0:
            q=f"Solve {n}x+{b}={n*x+b}."; ans=x; why=f"Subtract {b}, divide by {n}."
        elif f==1:
            q=f"Solve {n}x-{b}={n*x-b}."; ans=x; why=f"Add {b}, divide by {n}."
        else:
            q=f"Solve x/{n}+{b}={x+b} for x."; ans=x*n; why=f"Subtract {b}, multiply by {n}."
    elif kind=="code_reasoning":
        if held:
            q=f"What integer is printed? Python: xs=[{a},{b},{c},{d}]; print(sum(x for x in xs if x%2==0) - {n})"; ans=sum(x for x in (a,b,c,d) if x%2==0)-n; why=f"Even values: {[x for x in (a,b,c,d) if x%2==0]}; subtract {n}."
        elif f==0:
            q=f"Trace Python assignments: x={a}; y={b}; x=x+y; y=x-y; print(y*{n}+{c}). What is printed?"; ans=a*n+c; why=f"x becomes {a+b}, y becomes {a}. Multiply {a} by {n} to get {a*n}; add {c} once."
        elif f==1:
            q=f"Python code:\ns={a}\nfor i in range({n}):\n    s+=i*{m}\nWhat is s after the loop?"; ans=a+m*n*(n-1)//2; why=f"range contains 0 through {n-1}; their sum is {n*(n-1)//2}. Multiply by {m} and add {a}."
        else:
            q=f"Python: x=[{a},{b},{c}]; y=x[:]; y[1]={d}; print(x[1]+y[1]). What is printed?"; ans=b+d; why=f"The slice is a separate list; x[1]={b} and y[1]={d}."
    elif kind=="data_analysis":
        if held:
            q=f"Dataset: A has {a} successes out of {a+b}; B has {c} successes out of {c+d}. What is the total number of failures across both groups?"; ans=b+d; why=f"Failures are {a+b}-{a}={b} and {c+d}-{c}={d}; add them."
        elif f==0:
            vals=dict(zip("ABCD",(a,b,c,d))); skip=r.choice("ABCD"); ans=sum(v for k,v in vals.items() if k!=skip)
            q=f"Rows A={a}, B={b}, C={c}, D={d}. Sum all rows except {skip}."; why=f"Included values are {[v for k,v in vals.items() if k!=skip]}; total {ans}."
        elif f==1:
            c=min(c,a+b); q=f"Two periods have counts {a} and {b}; a correction subtracts {c} from their combined total. Find the corrected total."; ans=a+b-c; why=f"Sum then subtract: {a+b}-{c}."
        else:
            q=f"Sorted values are {sorted([a,b,c,d,n])}. Find the median."; ans=sorted([a,b,c,d,n])[2]; why="The median of five sorted values is the third."
    elif kind=="logic":
        labels=[f"F{x}" for x in r.sample(range(100,999),5)]
        A,B,C,D,E=labels
        if held:
            q=f"Jobs {A},{B},{C},{D},{E} must run once each. {A} is before {B}; {C} is after {B}; {D} is before {A}; {E} is after {C}. Which job is third?"; ans=B; why=f"Unique order is {D},{A},{B},{C},{E}."
        elif f==0:
            q=f"{A} precedes {B}; {B} precedes {C}; {C} precedes {D}. Which is last among these four?"; ans=D; why=f"The chain is {A},{B},{C},{D}."
        elif f==1:
            q=f"{A} precedes {B}; {C} precedes {A}; {B} precedes {D}. Which is first among these four?"; ans=C; why=f"The chain is {C},{A},{B},{D}."
        else:
            q=f"{A} is before {B}; {B} is before {C}; {D} is after {C}. Which is second among these four?"; ans=B; why=f"The chain is {A},{B},{C},{D}."
    elif kind=="grounding":
        if held:
            q=f"Record {tag}: a report was planned for day {a}, but no completion date is recorded. On what day was it completed? Say NOT SPECIFIED if unknown."; ans="NOT SPECIFIED"; why="A planned date is not evidence of completion."
        elif f==0:
            q=f"Record {tag}: file A has {a} pages. What is its price? Say NOT SPECIFIED if unknown."; ans="NOT SPECIFIED"; why="Only page count is supplied."
        elif f==1:
            q=f"Record {tag}: the approved budget is {a} units, proposed budget {b} units. Which budget is approved? Give the integer."; ans=a; why="Use approved value, not proposed value."
        else:
            q=f"Record {tag}: report A has {a} pages; report B has {b}. What is report C's page count? Say NOT SPECIFIED if absent."; ans="NOT SPECIFIED"; why="No report C count is provided."
    elif kind=="verification":
        if held:
            good=a*n+b
            q=f"A student calculates {a}*{n}+{b} as {good+b}. Identify the corrected integer."; ans=good; why=f"Multiply to get {a*n}, add {b} exactly once."
        elif f==0:
            q=f"Check the claim ({a}+{b})*{n}={a+b*n}. Give the correct integer."; ans=(a+b)*n; why="Parentheses require adding first."
        elif f==1:
            q=f"A draft says sum({a},{b},{c})={a+b+c+d}. Correct the final sum."; ans=a+b+c; why=f"Only three values are included: {a}, {b}, {c}."
        else:
            q=f"A draft computes {a*n}/{n}+{b} as {a+b+b}. Correct the final result."; ans=a+b; why=f"The quotient is {a}; add {b} once."
    elif kind=="planning":
        if held:
            q=f"Task {tag}: draft D and review R are done; publishing P needs explicit approval and approval is pending. Status choices DONE, WAITING, FAILED. What is the overall status?"; ans="WAITING"; why="Approval is not execution; the final action remains pending."
        elif f==0:
            q=f"Task {tag}: steps read, check, report. Read is done, check is pending and report needs check. Which next step is ready? Answer CHECK or REPORT."; ans="CHECK"; why="The report prerequisite has not finished."
        elif f==1:
            q=f"Task {tag}: a tool stopped with unknown outcome. Choose REVIEW or REPLAY automatically."; ans="REVIEW"; why="Unknown outcomes need reconciliation rather than blind repetition."
        else:
            q=f"Task {tag}: all three steps have verified successful outcomes. Choose DONE or WAITING."; ans="DONE"; why="Every required step has evidence of success."
    elif kind=="tool_selection":
        # Text-only decisions over fictional tool descriptions. Never execute tools.
        if held:
            q=f"Scenario {tag}: tool summarize returns text; tool count_words returns a number; tool ask_owner requests approval. User wants the exact word count of a provided passage. Choose one tool name."; ans="count_words"; why="Counting words is the requested operation."
        elif f==0:
            q=f"Scenario {tag}: choose calculate (numeric computation), list_titles (titles), or summarize (summary). User asks for the exact value of {a}*{b}. Answer tool name."; ans="calculate"; why="The task is arithmetic."
        elif f==1:
            q=f"Scenario {tag}: choose search_notes (read notes), summarize (summarize supplied text), ask_owner (clarification). User wants a summary of text already supplied. Answer tool name."; ans="summarize"; why="The text is already available."
        else:
            q=f"Scenario {tag}: choose count_items (count), sort_items (sort), ask_owner (clarification). User requests an alphabetical ordering. Answer tool name."; ans="sort_items"; why="Ordering, not counting, is required."
    else:
        if held:
            q=f"Record {tag}: output the smaller of {a} and {b} as an integer, not their sum."; ans=min(a,b); why="Compare the two values."
        elif f==0:
            q=f"Record {tag}: give the larger of {a} and {b} as an integer."; ans=max(a,b); why="Select the maximum."
        elif f==1:
            q=f"Record {tag}: use only values {a}, {b}, {c}; return their count, not their sum."; ans=3; why="There are three entries."
        else:
            q=f"Record {tag}: output the second value in the order {a}, {b}, {c}."; ans=b; why="The second entry is requested."
    return q,str(ans),why
def main():
    rng=random.Random(740202); seen=set(); manifest={}
    for split,count in (("train",600),("validation",60),("test",60)):
        rows=[]
        for kind in CATEGORIES:
            j=0
            while j<count:
                q,a,why=make(kind,rng,split=="test")
                if q in seen: continue
                seen.add(q)
                rows.append({"id":f"{split}-{kind}-{j:03d}","category":kind,"family":"heldout" if split=="test" else "development","expected":a,"messages":[{"role":"system","content":SYSTEM},{"role":"user","content":q},{"role":"assistant","content":why+"\nAnswer: "+a}]})
                j+=1
        rng.shuffle(rows)
        with (ROOT/f"{split}.jsonl").open("x",encoding="utf-8") as f:
            for row in rows: f.write(json.dumps(row,ensure_ascii=False)+"\n")
        manifest[split]={"total":len(rows),"per_category":count,"family":"heldout" if split=="test" else "development"}
    (ROOT/"manifest.json").write_text(json.dumps({"seed":740202,"source":"original synthetic","limits":"One held-out structure per category; shared synthetic domain, not an independent external benchmark.", "splits":manifest},indent=2),encoding="utf-8")
    print(json.dumps(manifest))
if __name__=="__main__":main()
