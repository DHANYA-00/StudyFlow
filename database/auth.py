import bcrypt
import secrets
import hashlib

from datetime import datetime, timedelta

from database.db import SessionLocal, User, AuthSession


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# REGISTER USER

def register_user(email, password):

    db = SessionLocal()

    try:
        email = email.strip().lower()

        existing_user = (
            db.query(User)
            .filter_by(email=email)
            .first()
        )

        if existing_user:
            return False, "Email already registered."

        password_hash = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        user = User(
            email=email,
            password_hash=password_hash
        )

        db.add(user)
        db.commit()

        return True, "Account created successfully!"

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# LOGIN USER

def login_user(email, password):

    db = SessionLocal()

    try:
        email = email.strip().lower()

        user = (
            db.query(User)
            .filter_by(email=email)
            .first()
        )

        if not user:
            return None

        password_matches = bcrypt.checkpw(
            password.encode("utf-8"),
            user.password_hash.encode("utf-8")
        )

        if password_matches:
            return {
                "id": user.id,
                "email": user.email
            }

        return None

    finally:
        db.close()


# CREATE PERSISTENT AUTHENTICATION SESSION

def create_auth_session(user_id, days=30):

    db = SessionLocal()

    try:

        # Generate a cryptographically secure random token
        token = secrets.token_urlsafe(32)

        # Store only the SHA-256 hash in the database
        token_hash = _hash_token(token)

        expires_at = datetime.utcnow() + timedelta(days=days)

        auth_session = AuthSession(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at
        )

        db.add(auth_session)
        db.commit()

        # Return the original token for browser-cookie storage
        return token

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# VALIDATE PERSISTENT AUTHENTICATION SESSION
# One query (session + user together) instead of two.

def validate_auth_session(token):

    if not token:
        return None

    db = SessionLocal()

    try:

        row = (
            db.query(AuthSession, User)
            .join(User, AuthSession.user_id == User.id)
            .filter(AuthSession.token_hash == _hash_token(token))
            .first()
        )

        if not row:
            return None

        auth_session, user = row

        # Check session expiration
        if auth_session.expires_at <= datetime.utcnow():

            db.delete(auth_session)
            db.commit()

            return None

        return {
            "id": user.id,
            "email": user.email
        }

    finally:
        db.close()


# REVOKE AUTHENTICATION SESSION

def revoke_auth_session(token):

    if not token:
        return

    db = SessionLocal()

    try:

        auth_session = (
            db.query(AuthSession)
            .filter_by(token_hash=_hash_token(token))
            .first()
        )

        if auth_session:

            db.delete(auth_session)
            db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()