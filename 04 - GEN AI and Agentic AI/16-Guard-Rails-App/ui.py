import streamlit as st

from backend import get_answer

st.title("🏦 ABC Bank Chatbot")

guardrails_on = st.toggle("Guardrails", value=True)
question = st.text_input("Ask your question")

if st.button("Ask", type="primary"):
    if question.strip():
        with st.spinner("Thinking..."):
            answer, sent_to_llm = get_answer(question, guardrails_on)

        st.subheader("Answer")
        st.write(answer)

        st.subheader("What the LLM received")
        st.code(sent_to_llm, language=None, wrap_lines=True)
    else:
        st.warning("Please enter a question")
