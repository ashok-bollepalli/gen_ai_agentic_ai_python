
import streamlit as st

from backend import get_response

# Page configuration
st.set_page_config(
    page_title="Gemini AI Chatbot",
    page_icon="🤖"
)

st.title("🤖 Gemini AI Chatbot")

st.caption("Powered by Google Gemini")

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display previous messages
for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
user_input = st.chat_input("Ask anything...")

if user_input:

    # Display user message
    with st.chat_message("user"):
        st.markdown(user_input)

    # Call backend
    try:
        with st.chat_message("assistant"):

            with st.spinner("Gemini is thinking..."):

                reply = get_response(
                    st.session_state.messages,
                    user_input
                )

                st.markdown(reply)

    except Exception as e:
        st.error(f"Error: {str(e)}")
