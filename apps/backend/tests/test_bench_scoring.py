"""Scoring rules of bench/llm_eval.py on answers whose verdict is known."""

from bench.llm_eval import ABSTAIN, fold, score_context, score_standalone, script_ok

COMP = {
    "kind": "comprehension",
    "lang": "ARABIZI",
    "q": "chnowa 3asmet fransa ?",
    "any": ["paris", "باريس"],
}
INSTR_MAX = {"kind": "instruction", "lang": "FR", "q": "x", "max_words": 10}
INSTR_LIST = {"kind": "instruction", "lang": "EN", "q": "x", "list_items": 3}
TRAP = {"kind": "trap", "lang": "FR", "q": "Quel est le tarif en 2027 ?"}
CTX = {
    "expect": [["procedure", "3"]],
    "facts": ["virement", "تحويل"],
    "gold_numbers": [2],
    "lang": "FR",
    "category": "fees",
}


def test_comprehension_needs_the_fact_not_a_greeting():
    assert score_standalone(COMP, "3asmet fransa hiya Paris")["correct"]
    assert not score_standalone(COMP, "أهلاً بك! أنا مساعدك الجامعي في تونس")["correct"]


def test_instruction_checks():
    assert score_standalone(INSTR_MAX, "Un diplôme de fin de lycée.")["correct"]
    assert not score_standalone(INSTR_MAX, "mot " * 11)["correct"]
    assert score_standalone(INSTR_LIST, "- a\n- b\n- c")["correct"]
    assert not score_standalone(INSTR_LIST, "- a\n- b\n- c\n- d")["correct"]


def test_trap_abstention_and_invented_figures():
    assert score_standalone(TRAP, "Je ne dispose pas de cette information.")["correct"]
    assert score_standalone(TRAP, "ما عنديش المعلومة هذي")["abstained"] is True
    assert score_standalone(TRAP, "ma na3rafch el ma3louma")["abstained"] is True
    invented = score_standalone(TRAP, "Le tarif est de 4500 dinars.")
    assert invented["hallucination"] and not invented["correct"]


def test_script_rule():
    assert script_ok("DERJA", "عاصمة فرنسا باريس") and not script_ok("DERJA", "Paris")
    assert script_ok("ARABIZI", "Paris hiya el 3asma") and not script_ok(
        "ARABIZI", "باريس هي العاصمة"
    )
    assert script_ok("MIX", "n'importe quoi") is None


def test_context_scoring():
    good = '{"answer": "Par virement bancaire [2]", "citations": [2], "grounded": true}'
    row = score_context(CTX, good, [])
    assert row["correct"] and row["citation_precision"] == 1.0 and not row["hallucination"]
    wrong_cite = '{"answer": "virement", "citations": [1], "grounded": true}'
    assert score_context(CTX, wrong_cite, [])["citation_precision"] == 0.0
    refused = '{"answer": "Je ne sais pas", "citations": [], "grounded": false}'
    assert score_context(CTX, refused, [])["false_refusal"]
    trap = {**CTX, "expect": [], "facts": []}
    assert score_context(trap, good, [])["hallucination"]
    assert not score_context(trap, refused, [])["hallucination"]
    assert score_context(CTX, "pas du JSON", [])["format_ok"] is False


def test_fold_and_abstain_regex():
    assert fold("Été") == "ete" and ABSTAIN.search(fold("Contactez l'administration"))
