"""Experimental contextual ranker: no assumption of proximity in PRNG seed space.
No raw utterance is persisted. Keep exploration, evidence shrinkage and distinct-text votes.
"""
from __future__ import annotations
from collections import defaultdict
import math
import re
import statistics

def features(text):
    words=re.findall(r"\w+",text,flags=re.UNICODE)
    n=len(words)
    return {"length":"short" if n<=8 else "medium" if n<=20 else "long",
            "punct":"question" if "?" in text else "exclaim" if "!" in text else "plain",
            "complex":"yes" if re.search(r"\d|[A-Z]{2,}|[-:;]",text) else "no"}

def rank(rows, text, key, *, min_evidence=4):
    target=features(text)
    by=defaultdict(dict)
    seen=set()
    for row in rows:
        seed=row.get("seed")
        digest=row.get("text_sha256")
        if type(seed) is not int or not 0<=seed<2**31 or not isinstance(digest,str):
            continue
        if digest==key:
            seen.add(seed)
        if type(row.get("approved")) is bool:
            by[seed][digest]=row
    ranked=[]
    for seed, cases in by.items():
        if seed in seen or len(cases)<min_evidence:
            continue
        values=list(cases.values())
        n=len(values)
        ok=sum(r["approved"] for r in values)
        # Use a conservative one-sided Wilson lower bound rather than a
        # perfect 1/1 seed. Historical observations remain observational.
        rate=ok/n
        if n>=8 and rate<.5:
            continue
        z=1.28
        lb=(rate+z*z/(2*n)-z*math.sqrt((rate*(1-rate)+z*z/(4*n))/n))/(1+z*z/n)
        if lb<.5:
            continue
        related=[r for r in values if r.get("text_features")==target]
        context=(sum(r["approved"] for r in related)+3*rate)/(len(related)+3)
        durations=[r["generation_ms"] for r in values if r["approved"] and type(r.get("generation_ms")) in (float,int) and r["generation_ms"]>0 and math.isfinite(r["generation_ms"])]
        ranked.append((seed,lb,context,n,statistics.median(durations) if durations else math.inf))
    return sorted(ranked,key=lambda x:(-x[1],-x[2],-x[3],x[4],x[0]))

def reorder(legacy, rows, text, key):
    """At most two evidence-backed choices; retain exploration and fallback."""
    preferred=rank(rows,text,key)
    if not preferred:
        return legacy
    known=[(x[0],"v044_evidence") for x in preferred[:2]]
    novel=[x for x in legacy if x[1]=="explore_guided" and x[0] not in {k[0] for k in known}]
    combined=known[:1]+novel[:1]+known[1:]+novel[1:]+list(legacy)
    chosen=[]
    for row in combined:
        if row[0] not in {x[0] for x in chosen}:
            chosen.append(row)
        if len(chosen)==4:break
    return chosen
