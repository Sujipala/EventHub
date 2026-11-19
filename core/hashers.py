from django.contrib.auth.hashers import PBKDF2PasswordHasher


class FastPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    """Test-only: identical algorithm to production, but cheap so the test-suite stays fast."""

    iterations = 1000
