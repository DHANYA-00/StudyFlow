import os

from dotenv import load_dotenv

# Load the local .env file (used on your own computer)
load_dotenv()


def get_secret(name, default=None):
    """
    Read a setting from Streamlit Cloud secrets first,
    then from the local .env file / environment variables.
    """
    try:
        import streamlit as st

        if name in st.secrets:
            return st.secrets[name]

    except Exception:
        pass

    return os.getenv(name, default)


# Database configuration
DATABASE_URL = get_secret(
    "DATABASE_URL",
    "sqlite:///studyflow.db"
)

# Some providers give "postgres://", SQLAlchemy needs "postgresql://"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql://",
        1
    )

# Groq configuration
GROQ_API_KEY = get_secret("GROQ_API_KEY")

GROQ_MODEL = get_secret(
    "GROQ_MODEL",
    "openai/gpt-oss-20b"
)