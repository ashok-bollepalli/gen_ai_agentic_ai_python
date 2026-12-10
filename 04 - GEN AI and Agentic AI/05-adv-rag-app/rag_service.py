"""
rag_service.py
--------------
Advanced RAG pipeline:

  question
     |
  1. Query Rewriting   (LLM makes the question search-friendly)
     |
  2. Retrieval         (search Chroma with original + rewritten query)
     |
  3. Re-ranking        (Cross-Encoder scores every chunk, keep best 4)
     |
  4. C-RAG grading     (LLM checks: is each chunk really relevant?)
     |      CORRECT   -> all chunks relevant   -> use documents
     |      AMBIGUOUS -> some chunks relevant  -> documents + web search
     |      INCORRECT -> no chunk relevant     -> web search only
     |
  5. Answer generation (llama3.2 answers using the final context)
"""

from langchain_ollama import ChatOllama
from sentence_transformers import CrossEncoder

from vector_store import retrieve

# ---------------- Models ----------------
llm = ChatOllama(model="llama3.2:latest", temperature=0)
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")


def ask_llm(prompt):
    """Send a prompt to llama3.2 and return plain text."""
    return llm.invoke(prompt).content.strip()


# ---------- 1. Query Rewriting ----------
def rewrite_query(question):
    prompt = f"""You are a search query optimizer.
Rewrite the user question into ONE clear and specific search query.
Add important keywords. Do not answer the question.
Return ONLY the rewritten query, nothing else.

User question: {question}
Rewritten query:"""
    return ask_llm(prompt).strip().strip('"')


# ---------- 2. Retrieval ----------
def retrieve_documents(question, rewritten_query, k=8):
    """Search with both queries and remove duplicate chunks."""
    all_docs = retrieve(question, k) + retrieve(rewritten_query, k)

    unique_docs, seen = [], set()
    for doc in all_docs:
        if doc.page_content not in seen:
            seen.add(doc.page_content)
            unique_docs.append(doc)
    return unique_docs


# ---------- 3. Re-ranking ----------
def rerank_documents(question, docs, top_n=4):
    """Cross-Encoder reads (question, chunk) together and gives a relevance score."""
    if not docs:
        return []
    pairs = [(question, doc.page_content) for doc in docs]
    scores = reranker.predict(pairs)
    ranked = sorted(zip(docs, scores), key=lambda item: item[1], reverse=True)
    return [(doc, float(score)) for doc, score in ranked[:top_n]]


# ---------- 4. C-RAG: grade + web fallback ----------
def is_relevant(question, doc):
    prompt = f"""You are a grader. Check if the document helps to answer the question.
Answer ONLY with one word: yes or no.

Question: {question}

Document:
{doc.page_content}

Relevant (yes/no):"""
    return ask_llm(prompt).lower().startswith("yes")


def web_search(query, max_results=3):
    """Free DuckDuckGo search. Returns a list of text snippets."""
    try:
        from ddgs import DDGS
        results = DDGS().text(query, max_results=max_results)
        return [f"{r['title']}: {r['body']} (source: {r['href']})" for r in results]
    except Exception as error:
        print("Web search failed:", error)
        return []


# ---------- 5. Answer Generation ----------
def generate_answer(question, context):
    prompt = f"""You are a helpful assistant.
Answer the question using ONLY the context below.
If the context does not contain the answer, say "I don't know based on the available information."

Context:
{context}

Question: {question}

Answer:"""
    return ask_llm(prompt)


# ================= Main pipeline =================
def answer_question(question):
    # 1. Rewrite
    rewritten_query = rewrite_query(question)

    # 2. Retrieve
    candidates = retrieve_documents(question, rewritten_query)

    # 3. Re-rank
    top_docs = rerank_documents(question, candidates)

    # 4. C-RAG: keep only chunks the LLM grades as relevant
    relevant_docs = [(doc, score) for doc, score in top_docs if is_relevant(question, doc)]

    if top_docs and len(relevant_docs) == len(top_docs):
        action = "CORRECT"
        web_results = []
    elif relevant_docs:
        action = "AMBIGUOUS"
        web_results = web_search(rewritten_query)
    else:
        action = "INCORRECT"
        web_results = web_search(rewritten_query)

    # Build final context
    context_parts = [
        f"[{doc.metadata['source']} - page {doc.metadata['page']}]\n{doc.page_content}"
        for doc, _ in relevant_docs
    ]
    context_parts += [f"[Web]\n{text}" for text in web_results]
    context = "\n\n".join(context_parts)

    # 5. Generate
    if context:
        answer = generate_answer(question, context)
    else:
        answer = "I don't know based on the available information."

    return {
        "answer": answer,
        "rewritten_query": rewritten_query,
        "crag_action": action,
        "candidates_found": len(candidates),
        "sources": [
            {
                "file": doc.metadata["source"],
                "page": doc.metadata["page"],
                "score": round(score, 3),
                "text": doc.page_content,
            }
            for doc, score in relevant_docs
        ],
        "web_results": web_results,
    }


if __name__ == "__main__":
    result = answer_question("What is Spring Boot?")
    print(result["answer"])
