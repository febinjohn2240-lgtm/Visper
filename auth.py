"""Simple username/password login for Streamlit apps (standard library only).

Users are defined in Streamlit secrets, never in code:

    [users]
    student = "pbkdf2_sha256$200000$<salt>$<hash>"   # made with: python make_password.py

A plain-text password also works, but hashes are strongly recommended.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Mapping

HASH_PREFIX = "pbkdf2_sha256"
ITERATIONS = 200_000
MAX_FAILS = 5
LOCK_SECONDS = 60


def hash_password(password: str, salt: str | None = None, iterations: int = ITERATIONS) -> str:
    """Return 'pbkdf2_sha256$iterations$salt$hash' for the given password."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()
    return f"{HASH_PREFIX}${iterations}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash (or a plain-text fallback), in constant time."""
    stored = str(stored)
    if stored.startswith(HASH_PREFIX + "$"):
        try:
            _, iterations, salt, digest = stored.split("$")
            calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(calc, digest)
    return hmac.compare_digest(password.encode(), stored.encode())


_DUMMY = hash_password("dummy-password", salt="0" * 32)


def load_users(raw: Mapping | None, legacy_password: str = "") -> dict[str, str]:
    """Normalise the [users] secrets table. Usernames are case-insensitive.

    If no users are configured but the old APP_PASSWORD secret exists, it becomes user 'admin'
    so an existing protected deployment never silently becomes public.
    """
    users: dict[str, str] = {}
    for name, value in (raw or {}).items():
        name, value = str(name).strip().lower(), str(value)
        if name and value:
            users[name] = value
    if not users and legacy_password:
        users["admin"] = legacy_password
    return users


def check_login(username: str, password: str, users: Mapping[str, str]) -> bool:
    stored = users.get((username or "").strip().lower())
    if stored is None:
        verify_password(password or "", _DUMMY)  # do similar work so timing does not reveal valid names
        return False
    return verify_password(password or "", stored)


# ---------- Streamlit UI ----------
def require_login(users: Mapping[str, str], title: str = "Sign in") -> str | None:
    """Show a login form and stop the app until the user signs in.

    Returns the signed-in username, or None when no users are configured (login disabled).
    """
    import streamlit as st

    if not users:
        return None
    if st.session_state.get("auth_user"):
        return st.session_state["auth_user"]

    st.subheader(title)
    remaining = int(st.session_state.get("auth_lock_until", 0) - time.time())
    if remaining > 0:
        st.error(f"Too many failed attempts. Try again in {remaining} seconds.")
        st.stop()

    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")

    if submitted:
        if check_login(username, password, users):
            st.session_state["auth_user"] = username.strip().lower()
            st.session_state["auth_fails"] = 0
            st.rerun()
        time.sleep(1)  # slow down guessing
        fails = st.session_state.get("auth_fails", 0) + 1
        st.session_state["auth_fails"] = fails
        if fails >= MAX_FAILS:
            st.session_state["auth_lock_until"] = time.time() + LOCK_SECONDS
            st.session_state["auth_fails"] = 0
            st.error(f"Too many failed attempts. Locked for {LOCK_SECONDS} seconds.")
        else:
            st.error("Incorrect username or password.")
    st.stop()


def render_logout(user: str | None) -> None:
    """Sidebar 'signed in as' line and a Log out button that wipes this session's data."""
    import streamlit as st

    if not user:
        return
    st.sidebar.caption(f"Signed in as **{user}**")
    if st.sidebar.button("Log out"):
        st.session_state.clear()
        st.rerun()
