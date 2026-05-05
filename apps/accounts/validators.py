import re

from django.core.exceptions import ValidationError


class CustomPasswordValidator:
    """
    Validate that a password contains:
    - At least 8 characters (handled by MinimumLengthValidator)
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one number
    - At least one special character
    """

    def validate(self, password, user=None):
        if not re.search(r"[A-Z]", password):
            raise ValidationError(
                "Password must contain at least one uppercase letter.",
                code="password_no_upper",
            )
        if not re.search(r"[a-z]", password):
            raise ValidationError(
                "Password must contain at least one lowercase letter.",
                code="password_no_lower",
            )
        if not re.search(r"\d", password):
            raise ValidationError(
                "Password must contain at least one number.",
                code="password_no_number",
            )
        if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?]", password):
            raise ValidationError(
                "Password must contain at least one special character.",
                code="password_no_special",
            )

    def get_help_text(self):
        return (
            "Your password must contain at least one uppercase letter, "
            "one lowercase letter, one number, and one special character."
        )
