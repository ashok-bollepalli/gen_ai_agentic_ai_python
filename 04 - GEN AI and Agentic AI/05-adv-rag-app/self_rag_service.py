"""
self_rag_service.py
-------------------
Self-RAG pipeline (retrieve -> critique -> generate -> reflect -> correct):

  question (+ chat history)
     |
  0. Condense            (follow-up -> standalone question)
     |
  1. Retrieval decision  (skip retrieval only for greetings / small talk)
     |
  2. Rewrite + retrieve + re-rank + grade   (shared with C-RAG)
     |    no relevant chunk? -> retry once with an alternative query
     |
  3. Generate            (ONLY from relevant chunks; "I don't know" otherwise)
     |
  4. Reflect             (is the answer grounded? does it answer the question?)
     |
  5. Self-correct        (one rewrite if a reflection check fails, then re-check)
"""

import re

from rag_common import (
    ANSWER_RULES,
    NO_ANSWER,
    ask_llm,
    ask_yes_no,
    condense_question,
    format_context,
    generate_answer,
    grade_documents,
    is_no_answer,
    rerank_documents,
    retrieve_documents,
    rewrite_query,
    source_list,
)

SMALL_TALK_RE = re.compile(
    r"^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|thanks?|thank you|thx|"
    r"ok(ay)?|cool|great|bye|goodbye|see you|who are you|what can you do)[\s!.?]*$",
    re.I,
)
SMALL_TALK_REPLY = ("Hello! I'm the SmartBank assistant. Ask me about SmartBank products, "
                    "account servicing, payments, security or policies.")


# 1. RETRIEVAL DECISION
def should_retrieve(question):
    """
    This assistant answers only from the knowledge base, so every real question
    needs retrieval. Asking a 3B LLM to decide skipped retrieval for normal
    questions ("How do I update my details?"), so only small talk is exempt.
    """
    return not SMALL_TALK_RE.match(question)


# 2b. ALTERNATIVE QUERY (used when the first retrieval finds nothing relevant)
def alternative_query(question, previous_query):
    prompt = f"""The search query below found no relevant banking documents.
Write ONE different search query for the same question, using synonyms and
related banking terms (e.g. "change" -> "update", "phone" -> "mobile number").
Return ONLY the query.

Question: {question}
Previous query: {previous_query}
New query:"""
    lines = ask_llm(prompt).strip().strip('"').splitlines()
    return lines[0].strip() if lines and lines[0].strip() else question


def retrieve_and_grade(question, query):
    candidates = retrieve_documents(question, query)
    graded = grade_documents(question, rerank_documents(question, candidates))
    return candidates, graded


# 4. REFLECTION
def check_grounding(answer, context):
    prompt = f"""You are a hallucination checker.
Are ALL factual claims in the answer supported by the context?
Respond with JSON: {{"grounded": "yes"}} or {{"grounded": "no"}}.

<context>
{context}
</context>

Answer:
{answer}"""
    return ask_yes_no(prompt, "grounded", default=True)


def check_answer_relevance(question, answer):
    prompt = f"""You are an answer quality checker.
Does the answer directly address the user's question?
Respond with JSON: {{"relevant": "yes"}} or {{"relevant": "no"}}.

Question: {question}

Answer:
{answer}"""
    return ask_yes_no(prompt, "relevant", default=True)


# 5. SELF-CORRECTION
def improve_answer(question, answer, context):
    prompt = f"""You are SmartBank's customer-support assistant. A previous answer
was either not supported by the context or did not answer the question.
Write a corrected answer.

{ANSWER_RULES}
- Remove every claim that is not in the context.

<context>
{context}
</context>

Question: {question}

Previous answer:
{answer}

Corrected answer:"""
    return ask_llm(prompt)


# ================= MAIN SELF-RAG =================
def answer_question(question, history=None, use_web=None):  # use_web: same signature as C-RAG
    standalone = condense_question(question, history)
    result = {
        "pipeline": "Self-RAG",
        "standalone_question": standalone,
        "retrieval_required": should_retrieve(standalone),
        "rewritten_query": None,
        "retrieval_retried": False,
        "candidates_found": 0,
        "relevant_documents": 0,
        "graded": [],
        "grounded": None,
        "answer_relevant": None,
        "self_corrected": False,
        "sources": [],
        "web_results": [],
    }

    # STEP 1: no retrieval needed -> small talk reply (never invent bank facts)
    if not result["retrieval_required"]:
        result["answer"] = SMALL_TALK_REPLY
        return result

    # STEP 2: rewrite + retrieve + re-rank + grade (retry once with a new query)
    query = rewrite_query(standalone)
    candidates, graded = retrieve_and_grade(standalone, query)
    if not any(g["relevant"] for g in graded):
        query = alternative_query(standalone, query)
        candidates, graded = retrieve_and_grade(standalone, query)
        result["retrieval_retried"] = True

    relevant = [g for g in graded if g["relevant"]]
    result.update(
        rewritten_query=query,
        candidates_found=len(candidates),
        relevant_documents=len(relevant),
        graded=[{"chunk": g["doc"].metadata.get("section") or g["doc"].metadata.get("chunk_id"),
                 "score": round(g["score"], 3), "relevant": g["relevant"],
                 "confidence": g["confidence"]} for g in graded],
        sources=source_list(relevant),
    )

    # Nothing relevant: say so instead of answering from general knowledge
    if not relevant:
        result["answer"] = NO_ANSWER
        return result

    # STEP 3: generate
    context = format_context([g["doc"] for g in relevant])
    answer = generate_answer(standalone, context)

    # STEP 4: reflect
    grounded = check_grounding(answer, context)
    answered = not is_no_answer(answer) and check_answer_relevance(standalone, answer)

    # STEP 5: self-correct once, then re-check
    if not grounded or not answered:
        answer = improve_answer(standalone, answer, context)
        result["self_corrected"] = True
        grounded = check_grounding(answer, context)
        answered = not is_no_answer(answer) and check_answer_relevance(standalone, answer)

    result.update(answer=answer, grounded=grounded, answer_relevant=answered)
    return result


# ================= TEST =================
if __name__ == "__main__":
    out = answer_question("How do I update my customer details?")
    print("\nANSWER:\n" + out["answer"])
    print("\nSELF-RAG DETAILS:")
    for key, value in out.items():
        if key not in ("answer", "sources", "graded"):
            print(f"{key}: {value}")
