"""
evaluate.py - quick regression test for both pipelines.

Run:  python evaluate.py            (both pipelines)
      python evaluate.py crag       (only C-RAG)
      python evaluate.py selfrag    (only Self-RAG)

A case passes when the expected section is among the context sources and the
answer is not "I don't know". Out-of-scope questions must return "I don't know".
"""

import sys
import time

import crag_service
import self_rag_service
from rag_common import is_no_answer

CASES = [
    # (question, expected section prefix or None for out-of-scope)
    ("How do I update my customer details?", "3. Updating customer details"),
    ("customer details update process", "3. Updating customer details"),
    ("How can I change my registered mobile number?", "3. Updating customer details"),
    ("I moved house, how do I change my address?", "3. Updating customer details"),
    ("What should I do if my transfer is pending?", None),
    ("How do I report an unauthorized debit?", "6. Unauthorized transaction"),
    ("Can a bank employee ask me for an OTP or PIN?", None),
    ("What information should I provide when raising a complaint?", "8. Complaints"),
    ("How do I check an EMI payment or request loan foreclosure?", "9. Personal loan servicing"),
    ("What should I do if I receive a suspicious banking link?", "7. Card safety"),
    ("How do I open a savings account?", "2. Savings account"),
    ("What is Spring Boot?", "OUT_OF_SCOPE"),
]

PIPELINES = {"crag": crag_service.answer_question, "selfrag": self_rag_service.answer_question}


def run(name, fn):
    passed = 0
    print(f"\n==================== {name} ====================")
    for question, expected in CASES:
        start = time.time()
        result = fn(question)
        sections = [s.get("section", "") for s in result["sources"]]
        no_answer = is_no_answer(result["answer"])
        if expected == "OUT_OF_SCOPE":
            ok = no_answer
        elif expected is None:  # answer may come from several sections
            ok = bool(sections) and not no_answer
        else:
            ok = any(s.startswith(expected) for s in sections) and not no_answer
        passed += ok
        extra = result.get("crag_action") or (
            f"grounded={result.get('grounded')} corrected={result.get('self_corrected')}")
        print(f"[{'PASS' if ok else 'FAIL'}] {question}  ({time.time() - start:.1f}s, {extra})")
        print(f"        sections: {sections}")
        print(f"        answer:   {result['answer'][:160].replace(chr(10), ' ')}")
    print(f"\n{name}: {passed}/{len(CASES)} passed")
    return passed == len(CASES)


if __name__ == "__main__":
    selected = sys.argv[1:] or list(PIPELINES)
    results = [run(name, PIPELINES[name]) for name in selected]
    sys.exit(0 if all(results) else 1)
