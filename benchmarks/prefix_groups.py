# SPDX-License-Identifier: EUPL-1.2
"""Compare resident workers. Limit external reuse to group-local prefix lengths."""
import time
from statistics import median

PASSAGE = (
    "Archive log. The north station stores spectra for 43 days. The south station "
    "keeps images for 17 days. Vega records temperature every six minutes. Orion "
    "tracks humidity every nine minutes. The primary mirror is in Rome. A second "
    "copy is in Geneva. A checksum is verified on arrival and again before restore. "
    "The transfer queue pauses during maintenance. In April, the north station "
    "processed 36 files. The south station processed 28. Each site keeps a local "
    "record of successful transfers. A missing checksum triggers manual review. "
    "Only approved operators can close an incident. The night shift begins at midnight."
)
QUESTIONS = [
    "Which city hosts the primary mirror?", "Which station stores images?",
    "How many days are spectra kept?", "When does the night shift begin?",
    "What does Vega record?", "Where is the second copy?",
    "What triggers manual review?", "How many files did the south station process?"
]


def groups(encode):
    def make(text, question):
        return encode(text+"\nAnswer briefly. "+question)
    shared=[make(PASSAGE,q) for q in QUESTIONS]
    nested=[make(PASSAGE+"\nSite "+site+" reported no data loss in May.",q)
            for q in QUESTIONS[:2] for site in ("North","South")]
    # Distinct first IDs, without ChatML or a shared system prefix.
    control=[[i+10]+ids[-48:] for i,ids in enumerate(shared[:4])]
    return {"document":(shared,8),"nested":(nested,4),"disjoint":(control,4)}


def reused(prompts):
    result=[0]*len(prompts)
    previous=[]
    for i in sorted(range(len(prompts)),key=prompts.__getitem__):
        ids=prompts[i]
        for x,y in zip(previous,ids[:-1]):
            if x!=y:
                break
            result[i]+=1
        previous=ids
    return result


def compare(worker,previous,inputs,external=None):
    results={}
    for name,(prompts,limit) in inputs.items():
        expected=reused(prompts)
        order=sorted(range(len(prompts)),key=prompts.__getitem__)
        gold=[previous.generate(ids,limit)["tokens"] for ids in prompts]
        def run(method):
            start=time.perf_counter()
            if method in ("fork","separate"):
                data=worker.branches(prompts,limit,share=method=="fork")
                rows=data["branches"]
                counts=expected if method=="fork" else [0]*len(prompts)
                if [r["reused"] for r in rows]!=counts:
                    raise RuntimeError("incorrect reuse accounting")
            else:
                rows=[None]*len(prompts)
                for i in order:
                    if method=="previous":
                        rows[i]=previous.generate(prompts[i],limit)
                    else:
                        # A single server slot may still restore earlier prompts
                        # from a second-level cache. Start each subtree cold.
                        r=external(prompts[i],limit,cache=expected[i]>0)
                        t=r["timings"]
                        if not 0<=t["cache_n"]<=expected[i]:
                            raise RuntimeError("external cache exceeds request-local prefix")
                        if t["prompt_n"]+t["cache_n"]!=len(prompts[i]):
                            raise RuntimeError("external cache accounting")
                        rows[i]=r
            elapsed=time.perf_counter()-start
            ids=[r["tokens"] for r in rows]
            if method!="llama.cpp" and ids!=gold:
                raise RuntimeError("branch output regression")
            return dict(wall_ms=elapsed*1000,tokens=ids,
                        equal=[x==y for x,y in zip(ids,gold)],
                        reused=[r["timings"]["cache_n"] if method=="llama.cpp"
                                else r.get("reused",0) for r in rows])
        methods=["previous","separate","fork"]+(["llama.cpp"] if external else [])
        samples={k:[] for k in methods}
        for rep in range(len(methods)):
            for method in methods[rep:]+methods[:rep]:
                samples[method].append(run(method))
        results[name]=dict(prompts=prompts,limit=limit,order=order,expected_reuse=expected,
             samples=samples,median_ms={k:median(r["wall_ms"] for r in v) for k,v in samples.items()})
    return results
