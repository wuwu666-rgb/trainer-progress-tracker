"""Rules for new passwords. Existing accounts keep the password they have."""

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256

# Frequently guessed passwords that are long enough to pass the length rule.
COMMON_PASSWORDS = frozenset("""
    12345678 123456789 1234567890 87654321 11223344 12341234 123123123
    password password1 password12 password123 password1234 passw0rd p@ssw0rd p@ssword
    qwerty123 qwertyui qwertyuiop 1q2w3e4r 1q2w3e4r5t 1qaz2wsx asdfghjk asdfghjkl zxcvbnm123
    abc12345 abcd1234 abcdefgh iloveyou iloveyou1 sunshine princess football baseball
    superman trustno1 welcome1 welcome123 letmein123 admin123 administrator changeme
    computer internet whatever starwars michelle jennifer
    fitness1 fitness123 workout1 workout123 trainer1 trainer123 training onetrainer repbook123
""".split())


def password_problem(password, email):
    """Return why a new password is not acceptable, or None."""
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        return f"Use a password of {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS or len(set(password)) == 1:
        return "That password is too easy to guess. Choose a different one."
    if lowered in (email, email.partition("@")[0]):
        return "Choose a password that is different from your email address."
    return None
