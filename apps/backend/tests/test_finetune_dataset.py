"""The training data must not teach a changed fact, a real school or an unreviewed sentence."""

import json
import re

from scripts.finetune import dataset, evaluate, scenarios
from scripts.rag_eval import tunisian_poc


def test_synthetic_answers_only_use_figures_and_citations_of_their_excerpts() -> None:
    for number in range(60):
        case = scenarios.scenario(number)
        for language in ("fr", "en", "ar", "derja"):
            question, answer, history = scenarios.texts(case, language)
            built = scenarios.messages(case, question, answer, history)
            excerpts = built[-2]["content"]
            reply = json.loads(built[-1]["content"])

            figures = tunisian_poc.numbers(reply["answer"]) - {"9"}
            assert figures <= tunisian_poc.numbers(excerpts), (number, language)
            assert reply["grounded"] == (case["kind"] not in ("missing", "clarify"))
            assert bool(reply["citations"]) == bool(re.search(r"\[1\]", reply["answer"]))
            assert not dataset.REAL_SCHOOLS.search(excerpts + reply["answer"] + question)


def test_a_draft_enters_the_dataset_only_once_a_person_approved_it_unchanged_in_facts() -> None:
    fees = next(i for i in range(20) if dataset.sheet_row("derja", i)["type"] == "fees")
    row = {k: str(v) for k, v in dataset.sheet_row("derja", fees).items()}
    assert not dataset.approved(row, "derja")

    row |= {"relecteur": "AB", "verdict": "ok"}
    assert dataset.approved(row, "derja") and not dataset.problems(row, "derja")

    row["reponse"] = re.sub(r"\d{4}", "9999", row["reponse"], count=1)
    assert dataset.problems(row, "derja")
    assert not dataset.approved(row | {"relecteur": row["auteur"]}, "derja")


def test_arabizi_starts_empty_and_a_scenario_stays_on_one_side() -> None:
    row = dataset.sheet_row("arabizi", 0)
    assert not row["question"] and not row["reponse"]

    sides = {dataset.split_of(f"sc{n:04d}") for n in range(200)}
    assert sides == {"train", "validation", "test"}
    assert dataset.split_of("sc0001") == dataset.split_of("sc0001")


def test_a_judge_that_starts_accepting_a_false_sentence_blocks_adoption() -> None:
    answer = {"status": "answered", "seconds": 1.0, "text": ""}
    checks = dict.fromkeys(("numbers_ok", "citations_ok", "names_ok", "tunisian"), True)
    base = {
        "model": "a",
        "tunisian": [{"answer": answer, "checks": checks}],
        "retention": [{"id": "x", "answer": answer}],
        "judge": [{"language": "fr", "supported": False, "accepted": False, "claim": "faux"}],
        "memory": [{"vram_mib": 1, "free_ram_gb": 1}],
    }
    tuned = base | {"judge": [base["judge"][0] | {"accepted": True}]}

    assert evaluate.blocking(base, base) == []
    assert evaluate.blocking(base, tuned)[0].startswith("juge")
