"""Create a login entry for Streamlit secrets.

Usage:   python make_password.py
Then paste the printed line under [users] in .streamlit/secrets.toml
(or in Streamlit Cloud: App settings -> Secrets).
"""
import getpass

from auth import hash_password


def main() -> None:
    username = input("Username: ").strip().lower()
    if not username:
        raise SystemExit("Username cannot be empty.")
    password = getpass.getpass("Password: ")
    if len(password) < 8:
        raise SystemExit("Use a password of at least 8 characters.")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    print("\nAdd this under [users] in your secrets:\n")
    print(f'{username} = "{hash_password(password)}"')


if __name__ == "__main__":
    main()
