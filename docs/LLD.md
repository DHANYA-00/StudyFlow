# StudyFlow --- Low-Level Design (LLD)

**Document type:** Low-Level Design\
**Project:** StudyFlow --- AI-Powered Learning Platform\
**Status:** Implementation-oriented design notes

------------------------------------------------------------------------

## 1. Purpose

This document describes the internal responsibilities, interactions,
logical data structures, validation rules, and important implementation
considerations for StudyFlow.

It is intended to help a developer understand how the application can be
implemented and maintained at code level. Where exact source signatures
or database columns are not available in this document, the design is
described logically and must be checked against the repository before
making code changes.

## 2. Technology Overview

  Layer                 Technology
  --------------------- ------------------------------------------
  UI                    Python, Streamlit, HTML, CSS
  Application logic     Python
  AI integration        Groq API
  Configured model      OpenAI GPT-OSS-20B
  ORM                   SQLAlchemy
  Database              PostgreSQL on Neon
  Password hashing      bcrypt
  Session persistence   Token-based sessions and browser cookies
  Hosting               Streamlit Community Cloud

## 3. Known Project Structure

The following paths have been used in the project. The list is not
intended to replace the current repository tree.

``` text
StudyFlow/
├── app.py
├── config/
│   └── settings.py
├── database/
│   ├── auth.py
│   ├── db.py
│   └── operations.py
├── modules/
│   ├── notes/
│   │   ├── notes_service.py
│   │   └── qa_service.py
│   └── quizzes/
│       └── quiz_service.py
├── ui/
│   ├── auth_view.py
│   └── style.css
├── assets/
├── requirements.txt
└── README.md
```

The actual repository may contain additional files. Check the current
branch for the complete structure.

## 4. Module Responsibilities

### 4.1 Application Entry Point --- `app.py`

Responsibilities:

-   Initialize application configuration and database setup.
-   Establish the main Streamlit application flow.
-   Determine whether a user is authenticated.
-   Route the user to authentication UI or the main application.
-   Render the dashboard and learning workspace.
-   Coordinate calls to database and service modules.

Design guidance:

-   Keep `app.py` focused on orchestration and page rendering.
-   Avoid putting raw SQL or large AI prompts directly in the entry
    point.
-   Keep user identity available to operations that read or modify
    personal data.
-   Avoid executing a costly AI request more than once for a single user
    action.

### 4.2 Configuration --- `config/settings.py`

Responsibilities:

-   Centralize application configuration.
-   Read provider credentials and database settings from environment
    variables or Streamlit secrets.
-   Provide model/provider configuration used by service modules.

Security rules:

-   Never hard-code real API keys, passwords, or production connection
    strings.
-   Do not print secret values in logs.
-   Keep local development configuration separate from deployed secrets.

### 4.3 Database Connection --- `database/db.py`

Responsibilities:

-   Configure the SQLAlchemy database engine.
-   Configure session creation.
-   Initialize database structures when required.
-   Provide a consistent database access mechanism to other modules.

Implementation considerations:

-   Use a managed SQLAlchemy session lifecycle.
-   Commit successful writes.
-   Roll back transactions after failures.
-   Close sessions reliably.
-   Avoid creating unnecessary database engines on every Streamlit
    rerun.
-   Keep connection configuration in one place.

### 4.4 Database Operations --- `database/operations.py`

Responsibilities:

-   Perform persistence operations for learning content and related
    records.
-   Create and retrieve subjects, modules, and learning units.
-   Save and retrieve generated notes.
-   Read and update learning progress.
-   Apply ownership filters so one user cannot access another user's
    data.

Logical operation groups:

  -----------------------------------------------------------------------
  Operation group                     Expected responsibility
  ----------------------------------- -----------------------------------
  Subject operations                  Create, list, retrieve, and delete
                                      subjects

  Module operations                   Create, list, retrieve, and delete
                                      modules

  Learning-unit operations            Create, retrieve, update, and
                                      delete learning units

  Notes operations                    Save and retrieve notes for a
                                      learning unit

  Progress operations                 Read and update the unit's status
  -----------------------------------------------------------------------

These are responsibility groups, not guaranteed function names. Use the
actual function names and signatures in the source code.

### 4.5 Authentication --- `database/auth.py`

Responsibilities:

-   Validate registration and login inputs.
-   Hash passwords with bcrypt during registration or password changes.
-   Verify passwords during login.
-   Create and validate authenticated sessions.
-   Associate session records with the correct user.

Expected authentication flow:

``` text
Registration:
Input -> Validate -> Hash password -> Save user -> Confirmation

Login:
Email + Password -> Find user -> Verify bcrypt hash
                 -> Create session -> Establish browser session

Protected request:
Browser session -> Validate token -> Resolve user
                -> Perform user-scoped operation
```

Important rules:

-   Never compare or store plain-text passwords in the database.
-   Never trust a user ID supplied by an untrusted form field as proof
    of identity.
-   Resolve the authenticated user from a validated session.
-   Expire and revoke sessions according to the application's session
    policy.
-   Treat browser cookies as untrusted input until validated
    server-side.

### 4.6 Authentication UI --- `ui/auth_view.py`

Responsibilities:

-   Render registration and login forms.
-   Collect credentials.
-   Display validation errors and authentication feedback.
-   Trigger the authentication functions.
-   Transition the user into the authenticated application flow.

The UI should not implement password hashing independently; that belongs
in the authentication layer.

### 4.7 Study Notes --- `modules/notes/notes_service.py`

Responsibilities:

-   Prepare the prompt for study-note generation.
-   Send learning material to the configured Groq model.
-   Receive and return generated notes.
-   Handle provider errors and unexpected responses.

Input concept:

  -----------------------------------------------------------------------
  Input                               Description
  ----------------------------------- -----------------------------------
  Learning-unit content               Source text provided by the student

  Subject type or style               Optional guidance for technical,
                                      numerical, or theory-oriented
                                      material

  Generation settings                 Model and output-token settings
  -----------------------------------------------------------------------

Output concept:

-   Generated study-note text suitable for display and persistence.

Prompt design principles:

1.  Treat the student's learning material as the source of truth.
2.  Preserve the order and important terminology of the source.
3.  Explain concepts in simple English.
4.  Explain why and how, not only what.
5.  Use examples, analogies, comparisons, and dry runs when they help
    understanding.
6.  Include likely misconceptions or exam traps where supported by the
    material.
7.  Do not invent formulas, algorithms, properties, or syllabus topics.
8.  Avoid unnecessary jargon, excessive tables, and overly long
    explanations.

Error handling:

-   Handle API authentication failures.
-   Handle rate limits and provider timeouts.
-   Handle malformed or empty model output.
-   Avoid saving an empty or failed response as valid notes.
-   Give the UI a clear error state rather than exposing raw provider
    details.

### 4.8 AI Teacher / Q&A --- `modules/notes/qa_service.py`

Responsibilities:

-   Accept a question about the current learning unit.
-   Construct context using the original learning-unit content.
-   Include generated notes as supporting context when available.
-   Send the request to the configured LLM.
-   Return an answer to the UI.

Context priority:

1.  Original learning-unit material --- primary source.
2.  Generated study notes --- supporting source.
3.  Conversation history --- only as much as is useful and safe to
    include.

Design considerations:

-   Keep the request focused on the current learning unit.
-   Limit conversation history to avoid excessively large requests.
-   Handle provider request-size and context-window errors.
-   Make it clear when the supplied material does not contain enough
    information to answer.
-   Do not imply that an answer is guaranteed to be correct.

### 4.9 Quiz Generation --- `modules/quizzes/quiz_service.py`

Responsibilities:

-   Generate five MCQs for the selected learning unit.
-   Use the learning material and/or saved notes as the source.
-   Return question text, options, and the correct answer in a format
    the UI can evaluate.
-   Avoid duplicate or ambiguous questions.

Logical quiz item structure:

``` json
{
  "question": "Question text",
  "options": [
    "Option A",
    "Option B",
    "Option C",
    "Option D"
  ],
  "correct_answer": "Option B",
  "explanation": "Short explanation based on the learning material"
}
```

This is an illustrative data shape. Confirm the actual response format
in the quiz service before changing the UI.

Validation rules:

-   A quiz contains exactly five questions.
-   Each question has a non-empty prompt.
-   Each question has the expected number of non-empty options.
-   The correct answer matches one of the available options or a stable
    option identifier.
-   Questions must be based on the selected learning unit.
-   Invalid model output should be rejected or handled rather than
    rendered as a valid quiz.

### 4.10 UI Styling --- `ui/style.css`

Responsibilities:

-   Define the visual theme and reusable styles.
-   Maintain the dark interface with purple and pink accents.
-   Style navigation, cards, forms, buttons, and learning content.
-   Keep styling concerns separate from business logic.

## 5. Logical Data Design

The following is a conceptual model. Exact table names, nullability,
constraints, and relationships must be confirmed from the SQLAlchemy
models in the repository.

### 5.1 User

  Logical field       Purpose
  ------------------- ----------------------------------------
  User ID             Unique account identifier
  Email               Login/account identifier
  Password hash       bcrypt hash; never plain-text password
  Created timestamp   Account creation time, if stored

### 5.2 Auth Session

  Logical field         Purpose
  --------------------- ------------------------------------
  Session ID            Unique session record
  User ID               Owner of the session
  Token or token hash   Session validation material
  Expiry timestamp      Session expiration, if implemented
  Created timestamp     Session creation time, if stored

Prefer storing a hash of a session token where supported by the
implementation design.

### 5.3 Subject

  Logical field   Purpose
  --------------- ---------------------------
  Subject ID      Unique subject identifier
  User ID         Owner of the subject
  Name            Subject name

### 5.4 Module

  Logical field   Purpose
  --------------- --------------------------
  Module ID       Unique module identifier
  Subject ID      Parent subject
  Name            Module name

### 5.5 Learning Unit

  Logical field      Purpose
  ------------------ ----------------------------------
  Learning Unit ID   Unique LU identifier
  Module ID          Parent module
  Name               Learning-unit title
  Content            Material supplied by the student

### 5.6 Study Notes

  Logical field               Purpose
  --------------------------- ----------------------------
  Notes ID                    Unique notes identifier
  Learning Unit ID            Related learning unit
  Notes content               Generated notes
  Created/updated timestamp   Optional audit information

### 5.7 Learning Progress

  Logical field                Purpose
  ---------------------------- -------------------------------------------------
  Progress ID or LU/user key   Identifies the progress record
  User ID                      User whose progress is tracked
  Learning Unit ID             Unit being tracked
  Status                       Completed / Partially Completed / Not Completed
  Completion timestamp         Optional timestamp when completed

The actual application may store status fields directly on a
learning-unit record. Do not create a separate table without first
checking the existing schema.

## 6. Validation Rules

  -----------------------------------------------------------------------
  Area                                Validation
  ----------------------------------- -----------------------------------
  Registration                        Required fields; valid email
                                      format; password policy

  Login                               Required credentials; generic
                                      failure message where appropriate

  Subject                             Non-empty name; valid authenticated
                                      owner

  Module                              Non-empty name; parent subject
                                      belongs to current user

  Learning unit                       Non-empty name; valid parent
                                      module; content handling limits

  Notes                               Do not persist empty or failed
                                      generation output

  Q&A                                 Non-empty question; context belongs
                                      to the current user

  Quiz                                Exactly five valid MCQs; valid
                                      options and correct answer

  Progress                            Status must be one of the three
                                      supported values

  Data access                         Verify ownership on every read,
                                      update, and delete
  -----------------------------------------------------------------------

## 7. Important Interaction Sequences

### 7.1 Generate Notes

``` text
Student
  |
  | Clicks Generate Notes
  v
Streamlit Learning Workspace
  |
  | Sends LU content and generation settings
  v
notes_service.py
  |
  | Builds prompt and calls provider
  v
Groq API / GPT-OSS-20B
  |
  | Returns generated notes
  v
notes_service.py
  |
  | Returns result
  v
Streamlit Learning Workspace
  |
  | Displays notes and requests persistence
  v
database/operations.py
  |
  | Saves notes
  v
PostgreSQL (Neon)
```

### 7.2 Ask a Question

``` text
Student -> Learning Workspace -> qa_service.py
                                  |
                                  | Build context:
                                  | LU content + saved notes
                                  v
                              Groq API
                                  |
                                  v
Student <- Learning Workspace <- Answer
```

### 7.3 Update Progress

``` text
Student -> Select status -> UI validation
                          -> Database operation
                          -> PostgreSQL
                          -> Refresh displayed status
```

## 8. State and Streamlit Considerations

Streamlit reruns the application after many interactions. The UI should
therefore handle state carefully.

-   Store only necessary transient UI state in `st.session_state`.
-   Avoid triggering the same AI request again during an unrelated
    rerun.
-   Clear or refresh cached data after a successful create, update, or
    delete operation.
-   Ensure cached results are scoped to the authenticated user.
-   Keep selected subject/module/LU identifiers consistent after reruns.
-   Avoid showing duplicate temporary messages or stale content.
-   Handle loading and error states explicitly.
-   Ensure a user logout clears the relevant authenticated UI state.

## 9. Caching Considerations

Caching can reduce repeated database reads, but it must not expose one
user's data to another.

-   Include user identity in the cache key or use a safe per-user cache
    strategy.
-   Invalidate relevant cached values after mutations.
-   Do not cache sensitive authentication data.
-   Do not cache AI output across different learning-unit content unless
    the cache key includes all relevant inputs and user permissions.
-   Use a suitable time-to-live for data that may change.

## 10. Error Handling

  -----------------------------------------------------------------------
  Failure                             Expected behavior
  ----------------------------------- -----------------------------------
  Database unavailable                Show a user-friendly error; do not
                                      report a write as successful

  Invalid login                       Show authentication failure without
                                      exposing sensitive account details

  AI provider timeout                 Show retry guidance; do not save an
                                      empty result

  AI rate limit                       Explain temporary unavailability

  Invalid AI output                   Validate and reject or safely
                                      recover

  Oversized Q&A context               Reduce optional history/context or
                                      show a clear error

  Unauthorized data access            Deny the operation

  Invalid progress value              Reject the update
  -----------------------------------------------------------------------

## 11. Testing Strategy

Suggested test areas:

### Authentication

-   Successful registration.
-   Duplicate account handling.
-   Successful login.
-   Incorrect password.
-   Expired or invalid session.
-   Logout and session revocation.

### Data isolation

-   User A cannot read User B's subjects or learning units.
-   User A cannot update or delete User B's content.
-   Notes and progress are scoped to the correct user.

### Learning content

-   Create subject, module, and learning unit.
-   Retrieve hierarchy.
-   Update and delete content.
-   Empty or invalid input handling.

### AI services

-   Notes generation with valid source content.
-   Provider error and timeout handling.
-   Q&A with and without saved notes.
-   Oversized context handling.
-   Quiz output contains exactly five valid questions.

### Progress

-   Each of the three valid statuses can be saved.
-   Invalid status is rejected.
-   Dashboard reflects the saved status.

## 12. Open Implementation Checks

Before using this document as an exact code-level specification, verify:

1.  Actual SQLAlchemy model and table names.
2.  Actual database columns and foreign-key constraints.
3.  Exact function names and signatures in `database/auth.py` and
    `database/operations.py`.
4.  Whether progress is stored in a separate table or on the
    learning-unit record.
5.  Exact session-token storage, expiry, and cookie flags.
6.  Exact quiz response structure and answer-evaluation implementation.
7.  Which operations are cached and how cache keys are scoped.
8.  Exact deletion behavior for subjects, modules, learning units,
    notes, and dependent records.
