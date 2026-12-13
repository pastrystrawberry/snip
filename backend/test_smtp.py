
from app.core.email import send_password_reset_code, EmailDeliveryError

recipient = input("biplavrout99@gmail.com").strip()

try:
    send_password_reset_code(
        recipient=recipient,
        code="123456"
    )
    print("Email sent successfully!")

except EmailDeliveryError as e:
    print(f"Email delivery failed: {e}")
