"""Retrieval experiments on the benchmark: each variant against the baseline, dev and held-out.

Same isolation as evaluate.py (test database, rolled back). The corpus is indexed once, then every
variant answers the answerable questions; results per split and language, latency per question,
and questions a variant ranks worse than the baseline on the held-out split.

    cd apps/backend
    uv run python -m scripts.rag_eval.experiments            # all variants
    uv run python -m scripts.rag_eval.experiments baseline lexicon-keyword
"""

import shutil
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

# Must run before any `app` import: points DATABASE_URL at the isolated test database.
from scripts.rag_eval import evaluate as ev

LANGUAGES = ev.LANGUAGES
# Folded like sc_fold (migration 0011) so Python and PostgreSQL agree on tokens.
_FOLD = str.maketrans(
    "àáâãäåçèéêëìíîïñòóôõöùúûüýÿœæأإآٱةى", "aaaaaaceeeeiiiinooooouuuuyyoaااااهي", "ـًٌٍَُِّْ"
)
# Core Tunisian education vocabulary seen in the dev failures (Derja in Arabic script, Arabizi),
# mapped to the official French and Modern Standard Arabic terms of the documents.
LEXICON = {
    "بريبا": "التحضيرية préparatoire",
    "البريبا": "التحضيرية préparatoire",
    "للبريبا": "التحضيرية préparatoire",
    "prepa": "préparatoire التحضيرية",
    "ليسانس": "الإجازة licence",
    "بالليسانس": "الإجازة licence",
    "licence": "الإجازة",
    "سيكل": "مرحلة cycle",
    "لسيكل": "مرحلة cycle",
    "انجينيور": "مهندس ingénieur",
    "ingenieur": "مهندس",
    "باك": "الباكالوريا baccalauréat",
    "الباك": "الباكالوريا baccalauréat",
    "بالباك": "الباكالوريا baccalauréat",
    "bac": "baccalauréat الباكالوريا",
    "انفو": "الإعلامية informatique",
    "info": "informatique الإعلامية",
    "اعلاميه": "informatique",
    "ماستر": "mastère master",
    "معاليم": "frais",
    "flous": "frais",
    "wra9i": "documents وثائق",
}


def fold(text: str) -> str:
    return text.lower().translate(_FOLD)


def expand(question: str) -> str:
    extra = []
    for token in fold(question).replace("?", " ").replace("؟", " ").split():
        if token in LEXICON and LEXICON[token] not in extra:
            extra.append(LEXICON[token])
    return f"{question} {' '.join(extra)}" if extra else question


def rewrite(settings, question: str) -> str:
    """Query rewriting by the chat model: a short French search query, never an answer."""
    import httpx

    prompt = (
        "Reformule la question de l'étudiant en une courte requête de recherche en français "
        "standard, avec les termes académiques officiels. Ne réponds pas à la question.\n"
        f"Question : {question}\nRequête :"
    )
    response = httpx.post(
        f"{settings.ollama_base_url}/api/chat",
        json={
            "model": settings.ollama_model,
            "stream": False,
            "think": False,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"temperature": 0, "num_predict": 48},
        },
        timeout=60,
    )
    return response.json()["message"]["content"].strip()


def variants(settings, institutions: dict) -> dict:
    from app.services import retrieval

    def plain(db, model, q, **options):
        return retrieval.search(db, q, model([q])[0], limit=5, **options)

    def weighted(weight):
        def run(db, model, q):
            saved, retrieval.KEYWORD_WEIGHT = retrieval.KEYWORD_WEIGHT, weight
            try:
                return plain(db, model, q)
            finally:
                retrieval.KEYWORD_WEIGHT = saved

        return run

    def lexicon_keyword(db, model, q):
        return retrieval.search(db, expand(q), model([q])[0], limit=5)

    def lexicon_both(db, model, q):
        wide = expand(q)
        return retrieval.search(db, wide, model([wide])[0], limit=5)

    def vector_lexicon(db, model, q):
        saved, retrieval.KEYWORD_WEIGHT = retrieval.KEYWORD_WEIGHT, 0.0
        try:
            return lexicon_both(db, model, q)
        finally:
            retrieval.KEYWORD_WEIGHT = saved

    def llm_rewrite(db, model, q):
        wide = f"{q} {rewrite(settings, q)}"
        return retrieval.search(db, wide, model([wide])[0], limit=5)

    def institution_filter(db, model, q):
        words = set(fold(q).replace("?", " ").split())
        named = {code for code in ("iit", "isb") if code in words}
        target = institutions[named.pop().upper()] if len(named) == 1 else None
        return plain(db, model, q, institution_id=target)

    def title_rerank(db, model, q):
        """Lightweight rerank: passage similarity + half the similarity of its section title."""
        vector = model([q])[0]
        candidates = retrieval.search(db, q, vector, limit=8)
        titles = sorted({p.section_title or "" for p in candidates})
        title_vectors = dict(zip(titles, model(titles), strict=True))

        def score(p):
            title = sum(
                a * b for a, b in zip(vector, title_vectors[p.section_title or ""], strict=True)
            )
            return (p.similarity or 0) + 0.5 * title

        return sorted(candidates, key=score, reverse=True)[:5]

    return {
        "baseline": plain,
        "keyword-0 (vecteur seul)": weighted(0.0),
        "keyword-0.1": weighted(0.1),
        "keyword-0.25": weighted(0.25),
        "keyword-0.5": weighted(0.5),
        "keyword-1.5": weighted(1.5),
        "lexicon-keyword": lexicon_keyword,
        "lexicon-both": lexicon_both,
        "vector+lexicon": vector_lexicon,
        "llm-rewrite": llm_rewrite,
        "institution-filter": institution_filter,
        "title-rerank": title_rerank,
    }


def main() -> int:
    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.core.db import engine
    from app.indexing_worker import embedder

    if not (engine.url.database or "").endswith("_test"):
        print(f"Refusé : la base {engine.url.database!r} n'est pas une base de test.")
        return 2
    settings, model = get_settings(), embedder(get_settings())
    model(["échauffement"])
    questions = [q for q in ev.DATASET["questions"] if q["expect"]]
    storage = Path(tempfile.mkdtemp(prefix="rag_exp_"))
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            keys, institutions = ev.index_corpus(conn, settings, model, storage)
            chosen = variants(settings, institutions)
            names = sys.argv[1:] or list(chosen)
            baseline: dict[str, int | None] = {}
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                for name in (["baseline"] if "baseline" not in names else []) + names:
                    run = chosen[name]
                    ranks: dict[tuple, list] = defaultdict(list)
                    seconds, worse = [], []
                    for item in questions:
                        started = time.perf_counter()
                        passages = run(db, model, item["q"])
                        seconds.append(time.perf_counter() - started)
                        rank = next(
                            (
                                i
                                for i, p in enumerate(passages, start=1)
                                if ev.matches(p, item["expect"], keys)
                            ),
                            None,
                        )
                        split = item["split"]
                        for group in ("all", item["lang"]):
                            ranks[(split, group)].append(rank)
                        if name == "baseline":
                            baseline[item["id"]] = rank
                        elif split == "heldout" and (rank or 99) > (baseline[item["id"]] or 99):
                            worse.append(item["id"])
                    if name not in names:
                        continue
                    latency = statistics.median(seconds) * 1000
                    print(f"\n### {name}  (latence médiane {latency:.0f} ms)")
                    for split in ("dev", "heldout"):
                        print(f"  {split:8} all     {ev.summarize(ranks[(split, 'all')])}")
                    for lang in LANGUAGES:
                        print(f"  heldout  {lang:7} {ev.summarize(ranks[('heldout', lang)])}")
                    if name != "baseline":
                        print(f"  moins bien classées que la référence : {worse or 'aucune'}")
        finally:
            transaction.rollback()
            model.close()
            shutil.rmtree(storage, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
