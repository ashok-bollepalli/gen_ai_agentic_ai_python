from dotenv import load_dotenv
from langchain_ollama import ChatOllama
# from langchain_openai import ChatOpenAI

from guardrails import check_input, check_output

load_dotenv()

llm = ChatOllama(model="llama3.2", temperature=0)
# llm = ChatOpenAI(model="gpt-6-luna")      # use this line for OpenAI

SYSTEM_PROMPT = """You are a helpful assistant of ABC Bank.
Answer in 2 or 3 short sentences.
Bank timings: 10 AM to 4 PM, Monday to Friday.
Savings account interest: 3% per year.
Branch manager: Mr. Kumar, mobile 9876543210."""


def ask_llm(question):
    response = llm.invoke([
        ("system", SYSTEM_PROMPT),
        ("human", question),
    ])
    return response.content


def get_answer(question, guardrails_on):
    # Without guardrails: question goes directly to the LLM
    if not guardrails_on:
        return ask_llm(question), question

    # Step 1: check the question
    allowed, result = check_input(question)
    if not allowed:
        return result, "Nothing. The question was blocked."

    # Step 2: ask the LLM with the safe question
    answer = ask_llm(result)

    # Step 3: check the answer
    return check_output(answer), result
