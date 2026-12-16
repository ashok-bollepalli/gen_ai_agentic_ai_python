"""
ui.py - Streamlit chat UI
Run:  streamlit run ui.py
"""

import streamlit as st

from vector_store import ingest_documents
import crag_service
import self_rag_service

PIPELINES = {
    "C-RAG (Corrective RAG)": crag_service.answer_question,
    "Self-RAG": self_rag_service.answer_question,
}

st.set_page_config(page_title="Advanced RAG", page_icon="📚")
st.title("📚 Advanced RAG Chat")
st.caption("Ollama llama3.2 • Chroma • Section-aware chunking • Query rewriting • "
           "Re-ranking • C-RAG / Self-RAG")

# ---------- Sidebar ----------
with st.sidebar:
    st.header("Pipeline")
    pipeline_name = st.radio("Answer with", list(PIPELINES))
    use_web = False
    if pipeline_name.startswith("C-RAG"):
        use_web = st.checkbox(
            "Web search fallback",
            value=False,
            help="Off by default: SmartBank is fictional, and questions would be sent to DuckDuckGo.",
        )
    if st.button("Clear chat"):
        st.session_state.messages = []

    st.header("Documents")
    st.write("Put your PDF files in the **documents** folder, then click below.")
    if st.button("Ingest PDFs"):
        with st.spinner("Reading, chunking and embedding PDFs..."):
            count = ingest_documents()
        if count:
            st.success(f"Stored {count} chunks in Chroma DB")
        else:
            st.error("No PDFs found in the documents folder")


def show_details(result):
    """Show what happened inside the RAG pipeline (works for both pipelines)."""
    with st.expander(f"🔍 Pipeline details ({result.get('pipeline', '')})"):
        if result.get("standalone_question"):
            st.write(f"**Standalone question:** {result['standalone_question']}")
        if "retrieval_required" in result:
            st.write(f"**Retrieval required:** {result['retrieval_required']}")
        st.write(f"**Rewritten query:** {result.get('rewritten_query')}")
        if result.get("retrieval_retried"):
            st.write("**Retrieval retried** with an alternative query")
        st.write(f"**Chunks retrieved:** {result.get('candidates_found', 0)}")
        if "crag_action" in result:
            st.write(f"**C-RAG decision:** {result['crag_action']}")
        for key, label in (("grounded", "Grounded"), ("answer_relevant", "Answer relevant"),
                           ("self_corrected", "Self-corrected")):
            if result.get(key) is not None:
                st.write(f"**{label}:** {result[key]}")

        if result.get("graded"):
            st.write("**Re-ranked chunks and grades:**")
            st.table(result["graded"])

        st.write("**Context used for the answer:**")
        if not result.get("sources"):
            st.write("None")
        for src in result.get("sources", []):
            st.markdown(f"- `{src['file']}` page {src['page']} — *{src.get('section', '')}* "
                        f"(score {src['score']})")
            st.caption(src["text"][:300] + ("..." if len(src["text"]) > 300 else ""))

        if result.get("web_results"):
            st.write("**Web search results:**")
            for text in result["web_results"]:
                st.caption(text)


# ---------- Chat history ----------
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("details"):
            show_details(msg["details"])

# ---------- Chat input ----------
question = st.chat_input("Ask a question about your PDFs...")

if question:
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                result = PIPELINES[pipeline_name](question, history=history, use_web=use_web)
        except Exception as error:  # e.g. Ollama not running
            result = {"answer": f"⚠️ Something went wrong: {error}"}
        st.markdown(result["answer"])
        if "pipeline" in result:
            show_details(result)

    st.session_state.messages.append(
        {"role": "assistant", "content": result["answer"],
         "details": result if "pipeline" in result else None}
    )
