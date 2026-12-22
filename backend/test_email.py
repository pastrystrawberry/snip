"""Stale manual SMTP smoke script; current core.email does not export send_email.

As written, importing this module fails before delivery. It is not a safe or
working pytest case and should be updated only with an explicitly chosen test API.
"""

from app.core.email import send_email

send_email(
    "your_personal_email@example.com",
    "SNIP SMTP Test",
    "Brevo SMTP is working!"
)

print("Email sent successfully")