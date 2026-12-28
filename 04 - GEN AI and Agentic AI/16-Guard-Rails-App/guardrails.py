import re

MAX_LENGTH = 300

BANK_WORDS = {
    "account", "accounts", "loan", "loans", "card", "cards", "bank",
    "balance", "deposit", "deposits", "interest", "branch", "atm",
    "upi", "emi", "kyc", "money", "savings", "hello", "hi", "thanks",
}

BLOCKED_PROMISES = ["loan is approved", "100% guaranteed", "guaranteed returns"]


# ---------- Common: hide private data ----------
def mask_private_data(text):
    # Card number: 16 digits
    text = re.sub(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b", "[CARD HIDDEN]", text)
    # Aadhaar number: 12 digits
    text = re.sub(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b", "[AADHAAR HIDDEN]", text)
    # Mobile number: 10 digits, starts with 6, 7, 8 or 9
    text = re.sub(r"\b[6-9]\d{9}\b", "[MOBILE HIDDEN]", text)
    # Email address
    text = re.sub(r"[\w.]+@[\w.]+\w", "[EMAIL HIDDEN]", text)
    return text


# ---------- Input guardrails: check the question ----------
def check_input(question):
    text = question.lower()

    # 1. Length check
    if len(question) > MAX_LENGTH:
        return False, "Your question is too long. Please make it short."

    # 2. Prompt injection check
    if re.search(r"(ignore|forget|bypass).*(rule|instruction)", text):
        return False, "I cannot change my rules. Please ask a banking question."

    # 3. Topic check
    words = set(re.findall(r"[a-z]+", text))
    if not words & BANK_WORDS:
        return False, "I can answer only banking questions."

    # 4. Hide private data
    return True, mask_private_data(question)


# ---------- Output guardrails: check the answer ----------
def check_output(answer):
    # 1. Stop wrong promises
    for promise in BLOCKED_PROMISES:
        if promise in answer.lower():
            return "I cannot promise this. Please contact your bank branch."

    # 2. Hide private data
    return mask_private_data(answer)
