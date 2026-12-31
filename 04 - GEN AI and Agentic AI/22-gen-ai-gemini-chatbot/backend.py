from dotenv import load_dotenv
from google import genai
import os

# load api key
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

# CREATE GEMINI CLIENT
client = genai.Client(api_key=API_KEY)

# Select Gemini model
MODEL = "gemini-4-carbon"


def get_response(chat_history, user_message):
    chat_history.append({
        "role": "user",
        "parts": [{"text": user_message}]
    })

    response = client.models.generate_content(
        model=MODEL,
        contents=chat_history
    )

    bot_reply = response.text

    # Add bot response to history
    chat_history.append({
        "role": "model",
        "parts": [{"text": bot_reply}]
    })

    return bot_reply
