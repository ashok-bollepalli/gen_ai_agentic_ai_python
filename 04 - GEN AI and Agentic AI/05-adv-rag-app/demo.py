def calculate_total(price, quantity):
    total = price * quantity
    discount = total * 0.10
    final_amount = total - discount

    return final_amount

price = 1000
quantity = 5

result = calculate_total(price, quantity)

print("Final Amount:", result)