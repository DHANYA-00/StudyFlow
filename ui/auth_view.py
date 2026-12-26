import re

import streamlit as st

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

AUTH_COOKIE_NAME = "studyflow_auth_token"
COOKIE_DAYS = 30


# --------------------------------------------------
# BROWSER COOKIE HELPERS
# --------------------------------------------------

def _write_cookie(cookie_text):
    """
    Runs a tiny script in the browser that writes the cookie.
    The page must NOT be rerun in the same run (st.rerun) or the
    browser never gets to execute it.
    """
    st.components.v1.html(
        f"""
        <script>
            const parentWindow = window.parent;
            const secure = parentWindow.location.protocol === "https:"
                ? "; Secure"
                : "";

            parentWindow.document.cookie = "{cookie_text}" + secure;
        </script>
        """,
        height=0
    )


def set_auth_cookie(token):
    """Keep the user logged in for COOKIE_DAYS days."""
    max_age = COOKIE_DAYS * 24 * 60 * 60

    _write_cookie(
        f"{AUTH_COOKIE_NAME}={token}; "
        f"Max-Age={max_age}; Path=/; SameSite=Lax"
    )


def delete_auth_cookie():
    """Remove the login cookie from the browser."""
    _write_cookie(
        f"{AUTH_COOKIE_NAME}=; Max-Age=0; Path=/; SameSite=Lax"
    )


# --------------------------------------------------
# NATIVE STREAMLIT COMPONENT - READ AUTH COOKIE
# --------------------------------------------------

_AUTH_COOKIE_READER = st.components.v2.component(
    "studyflow_auth_cookie_reader",
    js="""
    export default function(component) {
        const { setStateValue } = component;

        const cookieName = "studyflow_auth_token=";

        const cookie = document.cookie
            .split(";")
            .map(item => item.trim())
            .find(item => item.startsWith(cookieName));

        const token = cookie
            ? decodeURIComponent(
                cookie.substring(cookieName.length)
              )
            : "";

        setStateValue("cookie", token);
    }
    """
)


def get_auth_cookie():
    """
    Read the authentication cookie directly from the browser.

    Returns:
        None: Browser component has not returned a result yet.
        "": Cookie does not exist.
        str: Authentication token.
    """

    result = _AUTH_COOKIE_READER(
        key="studyflow_auth_cookie_reader",
        on_cookie_change=lambda: None
    )

    return result.cookie


# --------------------------------------------------
# PAGE PIECES
# --------------------------------------------------

def _brand():
    st.markdown(
        """
        <div class="auth-brand">
            <div class="auth-logo">📚</div>
            <div class="auth-title">StudyFlow</div>
            <div class="auth-tagline">
                Your personal AI-powered learning space
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )


def _heading(title, subtitle):
    st.markdown(
        f"""
        <div class="auth-heading">{title}</div>
        <div class="auth-sub">{subtitle}</div>
        """,
        unsafe_allow_html=True
    )


def _start_session(user, create_auth_session, remember):
    """
    Log the user in for this browser session.
    If "remember" is on, also create a 30-day login token.

    app.py writes the cookie on the next run.
    """

    st.session_state.current_user = user

    if not remember:
        return

    try:
        token = create_auth_session(user["id"])

        st.session_state.auth_token = token
        st.session_state.pending_cookie_token = token

    except Exception:
        st.toast(
            "You are logged in, but 'Remember me' could not be saved."
        )


# --------------------------------------------------
# LOGIN HANDLER
# --------------------------------------------------

def _handle_login(login_user, create_auth_session):
    """
    Runs as a form-submit callback.

    Streamlit automatically reruns the app after this callback.
    Therefore, do not call st.rerun() here.
    """

    email = st.session_state.get("login_email", "")
    password = st.session_state.get("login_password", "")
    remember_me = st.session_state.get("remember_me", True)

    if not email.strip() or not password:
        st.session_state.login_error = (
            "Please enter your email and password."
        )
        return

    try:
        with st.spinner("Logging you in..."):
            user = login_user(email.strip(), password)

    except Exception:
        st.session_state.login_error = (
            "Login failed. Please try again."
        )
        return

    if user:
        st.session_state.login_error = None

        _start_session(
            user,
            create_auth_session,
            remember_me
        )

    else:
        st.session_state.login_error = (
            "Incorrect email or password."
        )


# --------------------------------------------------
# REGISTRATION HANDLER
# --------------------------------------------------

def _handle_register(
    login_user,
    register_user,
    create_auth_session,
    email,
    password,
    confirm_password
):

    if not email.strip() or not password or not confirm_password:
        st.error("Please fill in all fields.")
        return

    if not EMAIL_PATTERN.match(email.strip()):
        st.error("Please enter a valid email address.")
        return

    if len(password) < 8:
        st.error("Password must contain at least 8 characters.")
        return

    if len(password.encode("utf-8")) > 72:
        st.error("Password is too long. Maximum 72 bytes allowed.")
        return

    if password != confirm_password:
        st.error("Passwords do not match.")
        return

    try:
        with st.spinner("Creating your account..."):
            success, message = register_user(email.strip(), password)

            user = (
                login_user(email.strip(), password)
                if success
                else None
            )

    except Exception:
        st.error("Account creation failed. Please try again.")
        return

    if not success:
        st.error(message)
        return

    # Log the new user in straight away
    if user:
        _start_session(user, create_auth_session, remember=True)
        st.rerun()

    else:
        st.success("Account created! Please log in.")


# --------------------------------------------------
# LOGIN / SIGN-UP PAGE
# --------------------------------------------------

def render_auth_page(
    login_user,
    register_user,
    create_auth_session
):
    """
    Draws a centered login / sign-up card.
    Call it when nobody is logged in, then call st.stop().
    """

    # Invisible marker: ui/styles.css uses it to style only this page
    st.markdown(
        '<span class="auth-marker"></span>',
        unsafe_allow_html=True
    )

    _brand()

    with st.container(border=True):

        login_tab, register_tab = st.tabs(
            ["Log in", "Create account"]
        )

        # ---------------- LOG IN ----------------

        with login_tab:

            _heading("Welcome back", "Log in to continue learning.")

            with st.form("login_form"):

                st.text_input(
                    "Email",
                    placeholder="you@example.com",
                    key="login_email"
                )

                st.text_input(
                    "Password",
                    type="password",
                    placeholder="Enter your password",
                    key="login_password"
                )

                st.checkbox(
                    "Remember me for 30 days",
                    value=True,
                    key="remember_me"
                )

                st.form_submit_button(
                    "Log in",
                    type="primary",
                    use_container_width=True,
                    on_click=_handle_login,
                    args=(
                        login_user,
                        create_auth_session
                    )
                )

            login_error = st.session_state.get("login_error")

            if login_error:
                st.error(login_error)

        # ---------------- CREATE ACCOUNT ----------------

        with register_tab:

            _heading(
                "Create your account",
                "It only takes a few seconds."
            )

            with st.form("register_form"):

                new_email = st.text_input(
                    "Email",
                    placeholder="you@example.com"
                )

                new_password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="At least 8 characters"
                )

                confirm_password = st.text_input(
                    "Confirm password",
                    type="password",
                    placeholder="Re-enter your password"
                )

                register_submitted = st.form_submit_button(
                    "Create account",
                    type="primary",
                    use_container_width=True
                )

            if register_submitted:
                _handle_register(
                    login_user,
                    register_user,
                    create_auth_session,
                    new_email,
                    new_password,
                    confirm_password
                )

    st.markdown(
        '<div class="auth-foot">'
        "Your notes and progress stay private to your account."
        "</div>",
        unsafe_allow_html=True
    )