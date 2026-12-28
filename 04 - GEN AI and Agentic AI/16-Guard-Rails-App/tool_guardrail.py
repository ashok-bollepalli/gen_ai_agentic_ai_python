# Run: python tool_guardrail.py  (no LLM needed)

SAFE_TOOLS = ["check_balance"]
APPROVAL_TOOLS = ["transfer_money"]
MAX_AMOUNT = 10000


def check_balance():
    return "Your balance is Rs. 25000"


def transfer_money(amount):
    return f"Rs. {amount} transferred"


def run_tool(tool_name, amount=0):
    # Safe tool: run it directly
    if tool_name in SAFE_TOOLS:
        return check_balance()

    # Risky tool: check the limit, then ask a human
    if tool_name in APPROVAL_TOOLS:
        if amount <= 0 or amount > MAX_AMOUNT:
            return "Blocked: amount is not in the allowed limit"

        choice = input(f"Approve transfer of Rs. {amount}? (yes/no): ")
        if choice == "yes":
            return transfer_money(amount)
        return "Stopped: human said no"

    # All other tools are blocked
    return "Blocked: this tool is not allowed"


# Suppose the AI agent selected these tools
print(run_tool("check_balance"))
print(run_tool("transfer_money", 5000))
print(run_tool("transfer_money", 50000))
print(run_tool("delete_account"))
