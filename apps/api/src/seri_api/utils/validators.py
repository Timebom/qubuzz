import re


class UserValidators:
    @staticmethod
    def validate_username(username: str) -> str:
        if not username or len(username.strip()) == 0:
            raise ValueError("Username cannot be empty")
        if len(username.strip()) < 3:
            raise ValueError("Username must be at least 3 characters long")
        if len(username.strip()) > 50:
            raise ValueError("Username cannot exceed 50 characters")
        if not re.match(r'^[a-zA-Z0-9_.-]+$', username.strip()):
            raise ValueError("Username can only contain letters, numbers, dots, hyphens, and underscores")
        return username.lower().strip()

    @staticmethod
    def validate_password(password: str) -> str:
        if len(password.strip()) < 6:
            raise ValueError("Password must be at least 6 characters long")
        if len(password.strip()) > 100:
            raise ValueError("Password cannot exceed 100 characters")
        return password.strip()

    @staticmethod
    def validate_email(email: str) -> str:
        """
        Validate an email address based on length and format.

        Args:
            email (str): The email address to validate.

        Returns:
            str: The validated email address.

        Raises:
            ValueError: If the email is invalid, too short, too long, or doesn't match the expected format.
        """
        if not email.strip():
            raise ValueError("Email cannot be empty")
        if len(email.strip()) < 3:
            raise ValueError("Email must be at least 3 characters long")
        if len(email.strip()) > 255:
            raise ValueError("Email cannot exceed 255 characters")

        # Basic email regex: local-part@domain.tld
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email.strip()):
            raise ValueError("Invalid email format")

        return email.strip()
