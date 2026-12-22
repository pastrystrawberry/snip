
"""Interactive SMTP smoke script for the password-reset-code helper.

It sends a fixed test code to the entered address through configured SMTP, so
use a controlled test mailbox and never treat it as an automated unit test.
"""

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
