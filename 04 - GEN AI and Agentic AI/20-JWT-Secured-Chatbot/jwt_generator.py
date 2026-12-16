import jwt
from datetime import datetime, timedelta, timezone

SECRET_KEY = 'sdjfslfjsljflsdjfldfj'

# User information
user = {
    "id": 101,
    "username": "ashok"
}


# Generate token
payload = {
    "user_id": user["id"],
    "username": user["username"],
    "exp": datetime.now(timezone.utc) + timedelta(minutes=30)
}

token = jwt.encode(
    payload,
    SECRET_KEY,
    algorithm='HS256'
)

print("Generated JWT Token : ")
print(token)

#----------validate token----------#

decoded_data = jwt.decode(
    token,
    SECRET_KEY,
    algorithms=["HS256"]
)

print("Token is valid!")
print(decoded_data)
