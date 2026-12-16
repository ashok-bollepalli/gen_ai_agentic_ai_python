"""
rag_service.py
--------------
Corrective RAG (C-RAG) pipeline:

  question (+ chat history)
     |
  0. Condense          (follow-up -> standalone question)
     |
  1. Query Rewriting   (LLM makes the question search-friendly)
     |
  2. Retrieval         (search Chroma with original + rewritten query)
     |
  3. Re-ranking        (Cross-Encoder scores every chunk, keep best 4)
     |
  4. C-RAG grading     (reranker decides clear cases, LLM grades the grey zone)
     |      CORRECT   -> a chunk is confidently relevant  -> use documents
     |      AMBIGUOUS -> only weakly relevant chunks      -> documents + web search*
     |      INCORRECT -> no relevant chunk                -> web search* or "I don't know"
     |
  5. Answer generation (answers ONLY from the final context, with citations)

  * Web search is OFF by default: SmartBank is fictional, so web results are
    noise, and sending customer questions to a third party is a privacy risk.
    Enable it with use_web=True or the env var CRAG_WEB_SEARCH=1.
"""

import os

from rag_common import (
    NO_ANSWER,
    condense_question,
    format_context,
    generate_answer,
    grade_documents,
    rerank_documents,
    retrieve_documents,
    rewrite_query,
    source_list,
)

WEB_SEARCH_DEFAULT = os.getenv("CRAG_WEB_SEARCH", "0").lower() in ("1", "true", "yes")


def web_search(query, max_results=3):
    """Free DuckDuckGo search. Returns a list of text snippets."""
    try:
        from ddgs import DDGS
        results = DDGS().text(query, max_results=max_results) or []
        return [f"{r['title']}: {r['body']} (source: {r['href']})" for r in results]
    except Exception as error:
        print("Web search failed:", error)
        return []


def decide_action(graded):
    """C-RAG decision based on the graded chunks."""
    if any(g["relevant"] and g["confidence"] == "high" for g in graded):
        return "CORRECT"
    if any(g["relevant"] for g in graded):
        return "AMBIGUOUS"
    return "INCORRECT"


# ================= Main pipeline =================
def answer_question(question, history=None, use_web=None):
    use_web = WEB_SEARCH_DEFAULT if use_web is None else use_web

    # 0. Condense follow-ups using chat history
    standalone = condense_question(question, history)

    # 1. Rewrite
    rewritten_query = rewrite_query(standalone)

    # 2. Retrieve
    candidates = retrieve_documents(standalone, rewritten_query)

    # 3. Re-rank
    top_docs = rerank_documents(standalone, candidates)

    # 4. C-RAG: grade and decide
    graded = grade_documents(standalone, top_docs)
    relevant = [g for g in graded if g["relevant"]]
    action = decide_action(graded)

    web_results = []
    if action != "CORRECT" and use_web:
        web_results = web_search(rewritten_query)

    # 5. Generate
    context = format_context([g["doc"] for g in relevant], web_results)
    answer = generate_answer(standalone, context) if context else NO_ANSWER

    return {
        "pipeline": "C-RAG",
        "answer": answer,
        "standalone_question": standalone,
        "rewritten_query": rewritten_query,
        "crag_action": action,
        "web_search_enabled": use_web,
        "candidates_found": len(candidates),
        "relevant_documents": len(relevant),
        "graded": [
            {"chunk": g["doc"].metadata.get("section") or g["doc"].metadata.get("chunk_id"),
             "score": round(g["score"], 3), "relevant": g["relevant"], "confidence": g["confidence"]}
            for g in graded
        ],
        "sources": source_list(relevant),
        "web_results": web_results,
    }


if __name__ == "__main__":
    result = answer_question("How do I update my customer details?")
    print(result["answer"])
    print("C-RAG action:", result["crag_action"])
