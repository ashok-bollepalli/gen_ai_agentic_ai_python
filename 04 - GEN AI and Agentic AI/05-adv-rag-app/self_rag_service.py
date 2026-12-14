
from langchain_ollama import ChatOllama
from sentence_transformers import CrossEncoder

from vector_store import retrieve

# ---------------- Models ----------------
llm = ChatOllama(
    model="llama3.2:latest",
    temperature=0
)

reranker = CrossEncoder(
    "cross-encoder/ms-marco-MiniLM-L-6-v2"
)


def ask_llm(prompt):
    return llm.invoke(prompt).content.strip()


# 1. RETRIEVAL DECISION
def should_retrieve(question):
    prompt = f"""
You are a retrieval decision agent.

Decide whether this question requires external
documents or a knowledge base.

Return ONLY YES or NO.

Question: {question}

Retrieve documents?
"""
    return ask_llm(prompt).upper().startswith("YES")


# 2. QUERY REWRITING
def rewrite_query(question):
    prompt = f"""
Rewrite this question as a search-friendly query.
Return only the query.

Question: {question}
"""
    return ask_llm(prompt).strip().strip('"')


# 3. DOCUMENT RETRIEVAL
def retrieve_documents(question, rewritten_query, k=8):

    docs = (
        retrieve(question, k)
        + retrieve(rewritten_query, k)
    )

    unique_docs = []
    seen = set()

    for doc in docs:
        if doc.page_content not in seen:
            seen.add(doc.page_content)
            unique_docs.append(doc)

    return unique_docs


# 4. RE-RANKING
def rerank_documents(question, docs, top_n=4):

    if not docs:
        return []

    pairs = [
        (question, doc.page_content)
        for doc in docs
    ]

    scores = reranker.predict(pairs)

    ranked = sorted(
        zip(docs, scores),
        key=lambda x: x[1],
        reverse=True
    )

    return [
        (doc, float(score))
        for doc, score in ranked[:top_n]
    ]


# 5. DOCUMENT RELEVANCE REFLECTION
def grade_document(question, doc):

    prompt = f"""
You are a document relevance evaluator.

Determine whether this document contains
information useful for answering the question.

Return ONLY YES or NO.

Question:
{question}

Document:
{doc.page_content}

Relevant?
"""

    return ask_llm(prompt).upper().startswith("YES")


# 6. GENERATE ANSWER
def generate_answer(question, context=""):

    prompt = f"""
You are a knowledgeable AI assistant.

Answer the user's question accurately.

Use the provided context as the primary source.
Do not invent facts or claim that unsupported
information came from the documents.

If context is empty, answer using your general
knowledge and mention uncertainty when necessary.

Context:
{context}

Question:
{question}

Answer:
"""

    return ask_llm(prompt)


# 7. GROUNDING REFLECTION
def check_grounding(question, answer, context):

    prompt = f"""
You are a hallucination detection agent.

Check whether the factual claims in the answer
are supported by the supplied context.

Return ONLY YES or NO.

YES = Claims are supported by context.
NO = Answer contains unsupported claims.

Question:
{question}

Context:
{context}

Answer:
{answer}

Is the answer grounded?
"""

    return ask_llm(prompt).upper().startswith("YES")


# 8. ANSWER RELEVANCE REFLECTION
def check_answer_relevance(question, answer):

    prompt = f"""
You are an answer quality evaluator.

Check whether the answer directly addresses
the user's question.

Return ONLY YES or NO.

Question:
{question}

Answer:
{answer}

Is the answer relevant?
"""

    return ask_llm(prompt).upper().startswith("YES")


# 9. SELF-CORRECTION
def improve_answer(question, answer, context):

    prompt = f"""
You are an answer correction agent.

Improve the answer based on the context.

Rules:
1. Answer the original question directly.
2. Remove unsupported factual claims.
3. Do not invent information.
4. If information is missing, clearly say so.

Question:
{question}

Context:
{context}

Previous answer:
{answer}

Corrected answer:
"""

    return ask_llm(prompt)


# ================= MAIN SELF-RAG =================

def answer_question(question):

    rewritten_query = None
    candidates = []
    relevant_docs = []
    context = ""

    # STEP 1: Decide whether retrieval is needed
    retrieval_required = should_retrieve(question)

    if retrieval_required:

        # STEP 2: Query rewriting
        rewritten_query = rewrite_query(question)

        # STEP 3: Retrieve documents
        candidates = retrieve_documents(
            question,
            rewritten_query
        )

        # STEP 4: Re-ranking
        top_docs = rerank_documents(
            question,
            candidates
        )

        # STEP 5: Grade documents
        relevant_docs = [
            (doc, score)
            for doc, score in top_docs
            if grade_document(question, doc)
        ]

        # Build context
        context = "\n\n".join(
            f"[{doc.metadata.get('source', 'Unknown')} "
            f"- page {doc.metadata.get('page', 'N/A')}]\n"
            f"{doc.page_content}"
            for doc, score in relevant_docs
        )

    # STEP 6: Generate initial answer
    answer = generate_answer(question, context)

    # STEP 7: Reflection and validation
    grounded = (
        check_grounding(question, answer, context)
        if context else True
    )

    relevant = check_answer_relevance(
        question,
        answer
    )

    # STEP 8: Self-correction (maximum one retry)
    corrected = False

    if not grounded or not relevant:

        answer = improve_answer(
            question,
            answer,
            context
        )

        corrected = True

        # Validate corrected answer
        grounded = (
            check_grounding(question, answer, context)
            if context else True
        )

        relevant = check_answer_relevance(
            question,
            answer
        )

    return {
        "answer": answer,
        "retrieval_required": retrieval_required,
        "rewritten_query": rewritten_query,
        "candidates_found": len(candidates),
        "relevant_documents": len(relevant_docs),
        "grounded": grounded,
        "answer_relevant": relevant,
        "self_corrected": corrected,
        "sources": [
            {
                "file": doc.metadata.get("source"),
                "page": doc.metadata.get("page"),
                "score": round(score, 3),
                "text": doc.page_content
            }
            for doc, score in relevant_docs
        ]
    }


# ================= TEST =================

if __name__ == "__main__":

    question = "What is Spring Boot?"

    result = answer_question(question)

    print("\nANSWER:")
    print(result["answer"])

    print("\nSELF-RAG DETAILS:")
    for key, value in result.items():
        if key != "answer" and key != "sources":
            print(f"{key}: {value}")
