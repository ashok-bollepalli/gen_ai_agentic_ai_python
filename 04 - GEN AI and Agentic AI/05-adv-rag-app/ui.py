"""
ui.py - Streamlit chat UI
Run:  streamlit run ui.py
"""

import streamlit as st

from vector_store import ingest_documents
from rag_service import answer_question

st.set_page_config(page_title="Advanced RAG", page_icon="📚")
st.title("📚 Advanced RAG Chat")
st.caption("Ollama llama3.2 • Chroma • Semantic chunking • Query rewriting • Re-ranking • C-RAG")

# ---------- Sidebar: ingestion ----------
with st.sidebar:
    st.header("Documents")
    st.write("Put your PDF files in the **documents** folder, then click below.")
    if st.button("Ingest PDFs"):
        with st.spinner("Reading, chunking and embedding PDFs..."):
            count = ingest_documents()
        if count:
            st.success(f"Stored {count} chunks in Chroma DB")
        else:
            st.error("No PDFs found in the documents folder")

# ---------- Chat history ----------
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


def show_details(result):
    """Show what happened inside the RAG pipeline."""
    with st.expander("🔍 Pipeline details"):
        st.write(f"**Rewritten query:** {result['rewritten_query']}")
        st.write(f"**Chunks retrieved:** {result['candidates_found']}")
        st.write(f"**C-RAG decision:** {result['crag_action']}")

        st.write("**Relevant chunks (after re-ranking + grading):**")
        if not result["sources"]:
            st.write("None")
        for src in result["sources"]:
            st.markdown(f"- `{src['file']}` page {src['page']} (score {src['score']})")
            st.caption(src["text"][:300] + "...")

        if result["web_results"]:
            st.write("**Web search results:**")
            for text in result["web_results"]:
                st.caption(text)


# ---------- Chat input ----------
question = st.chat_input("Ask a question about your PDFs...")

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            result = answer_question(question)
        st.markdown(result["answer"])
        show_details(result)

    st.session_state.messages.append({"role": "assistant", "content": result["answer"]})
