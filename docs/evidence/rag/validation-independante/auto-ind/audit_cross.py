"""Cross-draw audit: ALL remaining B questions against ALL A questions (read-only; writes audit-croise-A-B.json).
Frozen rules = identical evidence span, question cosine >= 0.75. The 'equivalent facts' and cosine >= 0.6 findings are INFORMATIVE (documented limitation), not rejection rules."""
import json

from common import HERE, alnum, cosine, grams, words

A = [json.loads(x) for x in (HERE / "AUTO-IND-A.jsonl").open(encoding="utf-8")]
B = [json.loads(x) for x in (HERE / "AUTO-IND-B.jsonl").open(encoding="utf-8")]
ja = lambda s: set(words(s))  # noqa: E731
res = {"span_identique": [], "span_contenu": [], "faits_equivalents_jaccard>=0.6": [], "questions_cosinus>=0.6": [], "questions_cosinus>=0.75": [], "meme_page_source_et_question_proche>=0.5": []}
Aans = [a for a in A if a["type"] == "answerable"]
for b in B:
    gb = grams(b["question"])
    for a in A:
        c = cosine(gb, grams(a["question"]))
        if c >= 0.6:
            res["questions_cosinus>=0.6"].append((b["id"], a["id"], round(c, 2)))
        if c >= 0.75:
            res["questions_cosinus>=0.75"].append((b["id"], a["id"], round(c, 2)))
    if b["type"] != "answerable":
        continue
    eb = alnum(b["evidence"])
    for a in Aans:
        ea = alnum(a["evidence"])
        if eb == ea:
            res["span_identique"].append((b["id"], a["id"]))
        elif eb in ea or ea in eb:
            res["span_contenu"].append((b["id"], a["id"]))
        j = len(ja(b["evidence"]) & ja(a["evidence"])) / max(1, len(ja(b["evidence"]) | ja(a["evidence"])))
        if j >= 0.6 and eb != ea:
            res["faits_equivalents_jaccard>=0.6"].append((b["id"], a["id"], round(j, 2)))
        if b["source_page"] == a["source_page"] and cosine(gb, grams(a["question"])) >= 0.5:
            res["meme_page_source_et_question_proche>=0.5"].append((b["id"], a["id"]))
eq = {(x[0], x[1]) for k in ("span_contenu", "faits_equivalents_jaccard>=0.6") for x in res[k]
      if set(next(b for b in B if b["id"] == x[0])["expected_urls"]) & set(next(a for a in Aans if a["id"] == x[1])["expected_urls"])}
res["faits_equivalents_meme_page (limite documentee)"] = sorted(eq)
json.dump(res, open(HERE / "audit-croise-A-B.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("AUDIT", {k: len(v) for k, v in res.items()}, "| B distincts en faits équivalents :", len({x[0] for x in eq}))
