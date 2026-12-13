from app.core.email import send_email

send_email(
    "your_personal_email@example.com",
    "SNIP SMTP Test",
    "Brevo SMTP is working!"
)

print("Email sent successfully")