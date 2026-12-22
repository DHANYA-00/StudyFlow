# StudyFlow --- High-Level Design (HLD)

**Document type:** High-Level Design\
**Project:** StudyFlow --- AI-Powered Learning Platform\
**Status:** Project documentation\
**Primary stack:** Python, Streamlit, Groq API, OpenAI GPT-OSS-20B,
SQLAlchemy, PostgreSQL (Neon)

------------------------------------------------------------------------

## 1. Purpose

This document describes StudyFlow's high-level architecture, major
components, data flow, external dependencies, and deployment model. It
is intended to explain how the system is organized without going into
every implementation detail.

## 2. System Overview

StudyFlow is an AI-powered learning platform that helps students
understand and revise their own learning materials. A student organizes
content into **Subjects → Modules → Learning Units (LUs)**, pastes
material into a learning unit, and uses AI-powered notes, explanations,
question answering, and quizzes to study it.

The platform also provides individual user accounts, saved learning
materials, and learning-unit completion status.

### Main capabilities

-   Account registration and login.
-   Subject, module, and learning-unit organization.
-   AI-generated study notes based on supplied learning material.
-   Contextual AI question answering.
-   Five-question multiple-choice quizzes with feedback.
-   Learning-unit progress status: Completed, Partially Completed, or
    Not Completed.
-   Persistent storage of user learning content and generated notes.

## 3. Goals and Non-Goals

### Goals

1.  Make difficult learning material easier to understand.
2.  Keep the original learning material as the primary source for
    AI-generated content.
3.  Keep notes and learning content available for later revision.
4.  Organize learning content in a simple hierarchy.
5.  Keep each user's learning data separated.
6.  Provide a straightforward student-focused interface.

### Non-goals

-   Replacing a college's official learning-management system.
-   Guaranteeing that every AI-generated explanation is error-free.
-   Providing a full collaborative classroom or social-learning
    platform.
-   Training or fine-tuning a foundation model.
-   Claiming retrieval-augmented generation (RAG) unless a
    retrieval/indexing pipeline is added to the implementation.

## 4. Architecture Overview

StudyFlow follows a layered application design.

``` text
+------------------------------------------------------+
|                    Student / Browser                 |
+----------------------------+-------------------------+
                             |
                             v
+------------------------------------------------------+
|              Presentation Layer                     |
|                 Streamlit UI                         |
|  Login / Register | Dashboard | Learning Workspace   |
+----------------------------+-------------------------+
                             |
                             v
+------------------------------------------------------+
|                Application Layer                     |
|  Authentication | Learning Content | Notes | Q&A     |
|  Quiz | Progress Management                          |
+----------------------------+-------------------------+
                             |
               +-------------+-------------+
               |                           |
               v                           v
+----------------------------+  +----------------------+
|       Data Access Layer    |  |     AI Integration   |
|         SQLAlchemy         |  |       Groq API        |
|                            |  |  OpenAI GPT-OSS-20B   |
+-------------+--------------+  +----------------------+
              |
              v
+------------------------------------------------------+
|             PostgreSQL Database                     |
|                 Hosted on Neon                       |
+------------------------------------------------------+
```

The diagram represents logical responsibilities. It does not imply that
every layer runs as a separate deployed service; the application is
deployed as a Streamlit application.

## 5. Major Components

### 5.1 Presentation Layer

**Technology:** Streamlit, HTML, CSS

Responsibilities:

-   Display registration and login screens.
-   Display the dashboard and learning-content hierarchy.
-   Collect subject, module, learning-unit name, and learning material.
-   Display generated notes and AI explanations.
-   Provide question-and-answer and quiz interactions.
-   Allow users to update learning-unit status.

The UI collects input and displays results. Business rules and database
operations should remain in the relevant service or database modules
rather than being duplicated throughout the UI.

### 5.2 Authentication Component

**Known technologies:** Python, bcrypt, token-based sessions, browser
cookies.

Responsibilities:

-   Register users and authenticate login attempts.
-   Hash passwords before storing them.
-   Verify submitted passwords against stored password hashes.
-   Maintain an authenticated session.
-   Associate learning data with the authenticated user.

Passwords should never be stored as plain text. Session tokens should be
unpredictable, handled securely, and validated on protected operations.

### 5.3 Learning Content Component

Responsibilities:

-   Create and retrieve subjects, modules, and learning units.
-   Store the learning material supplied by the student.
-   Preserve the hierarchy between subjects, modules, and learning
    units.
-   Ensure users can access only their own learning content.

### 5.4 AI Study Notes Component

**Known integration:** Groq API using the OpenAI GPT-OSS-20B model.

Responsibilities:

-   Accept the learning-unit content and relevant instructions.
-   Request structured, student-friendly study notes from the model.
-   Display the generated notes.
-   Save notes for future revision.

The learning material supplied by the student is the primary source for
the generated notes. The model should not be instructed to invent
syllabus content or unsupported facts.

### 5.5 AI Question-Answering Component

Responsibilities:

-   Accept a student's question from the learning workspace.
-   Use the original learning-unit content as the primary context.
-   Use generated notes as supporting context where available.
-   Return an explanation relevant to the current learning unit.

### 5.6 Quiz Component

Responsibilities:

-   Generate exactly five multiple-choice questions for a quiz session.
-   Base questions on the learning-unit content and/or its generated
    notes.
-   Present answer choices.
-   Evaluate submitted answers and show feedback.

### 5.7 Progress Component

Responsibilities:

-   Store a learning-unit status.
-   Support the three statuses:
    -   `Completed`
    -   `Partially Completed`
    -   `Not Completed`
-   Retrieve status for display on the dashboard or learning interface.

A completion timestamp may be stored by the implementation when a unit
is marked completed. The current product description promises status
tracking, not a visible study-history timeline.

### 5.8 Data Access Component

**Technology:** SQLAlchemy\
**Database:** PostgreSQL hosted on Neon

Responsibilities:

-   Manage database connectivity.
-   Map application data to relational tables.
-   Execute create, read, update, and delete operations.
-   Keep database operations separate from presentation code where
    practical.

## 6. High-Level Data Model

The following is a logical data model. Confirm the exact table and
column names against the current SQLAlchemy models before treating it as
a database migration specification.

  -----------------------------------------------------------------------
  Entity                  Purpose                 Typical relationship
  ----------------------- ----------------------- -----------------------
  User                    Stores account identity One user owns many
                          and password hash       subjects and sessions

  AuthSession             Stores an authenticated Belongs to one user
                          session/token record    

  Subject                 Top-level learning      Belongs to one user;
                          category                contains modules

  Module                  Groups related learning Belongs to one subject
                          units                   

  LearningUnit            Stores a unit name and  Belongs to one module
                          source learning         
                          material                

  StudyNote               Stores generated notes  Belongs to one learning
                          for a learning unit     unit

  LearningProgress        Stores a user's status  Associated with a user
                          for a learning unit     and learning unit
  -----------------------------------------------------------------------

### Logical relationships

``` text
User
 ├── AuthSession
 └── Subject
      └── Module
           └── LearningUnit
                ├── StudyNote
                └── LearningProgress
```

Depending on the actual schema, progress may be stored directly on the
learning-unit record rather than in a separate table. The diagram is
conceptual, not a claim about exact table implementation.

## 7. Key Data Flows

### 7.1 Registration and Login

1.  The user submits account details.
2.  The authentication component validates the input.
3.  During registration, the password is hashed using bcrypt.
4.  Account information is stored in PostgreSQL.
5.  During login, the submitted password is checked against the stored
    hash.
6.  A valid login establishes an authenticated session.
7.  Protected application operations use the authenticated user's
    identity.

### 7.2 Create and View Learning Content

1.  The authenticated user selects or enters a subject.
2.  The user selects or enters a module.
3.  The user creates a learning unit and supplies its content.
4.  The application stores the hierarchy and content.
5.  The dashboard retrieves the user's learning structure.
6.  The learning workspace displays the selected unit.

### 7.3 Generate and Save Study Notes

1.  The user opens a learning unit.
2.  The application sends the learning material and generation
    instructions to the AI integration.
3.  The model generates study notes.
4.  The application displays the result.
5.  The notes are saved in PostgreSQL for later revision.

### 7.4 Ask the AI Teacher

1.  The user submits a question from a learning unit.
2.  The application prepares context from the original learning material
    and, where available, saved notes.
3.  The question and context are sent to the AI model.
4.  The generated answer is displayed in the learning workspace.

### 7.5 Take a Quiz

1.  The user requests a quiz.
2.  The application requests five MCQs based on the selected learning
    unit.
3.  The questions and options are displayed.
4.  The user selects answers.
5.  The application evaluates the answers and displays feedback.

### 7.6 Update Learning Progress

1.  The user selects a progress status.
2.  The application validates the requested status.
3.  The status is saved against the relevant learning unit and user.
4.  The UI refreshes the displayed status and dashboard counts.

## 8. External Dependencies

  -----------------------------------------------------------------------
  Dependency                          Role
  ----------------------------------- -----------------------------------
  Groq API                            Provides access to the configured
                                      language model

  OpenAI GPT-OSS-20B                  Model used for study-note and
                                      conversational generation through
                                      the configured provider

  Neon                                Managed PostgreSQL hosting

  Streamlit Community Cloud           Hosts the Streamlit application
  -----------------------------------------------------------------------

Availability, rate limits, model access, and pricing are controlled by
the respective providers and may change.

## 9. Deployment View

``` text
Student Browser
      |
      v
Streamlit Community Cloud
      |
      +------> Groq API
      |          |
      |          v
      |     Configured LLM
      |
      +------> Neon PostgreSQL
```

The deployed application requires configuration for its database
connection and AI provider credentials. Secrets must be supplied through
deployment secrets or environment configuration and must not be
committed to source control.

## 10. Security and Reliability Considerations

-   Hash passwords with bcrypt; never store plain-text passwords.
-   Keep API keys and database credentials outside source control.
-   Enforce user ownership checks on reads and writes.
-   Validate user input and status values.
-   Use secure, unpredictable session tokens and appropriate cookie
    settings.
-   Handle AI provider timeouts, rate limits, and API errors.
-   Avoid logging passwords, session tokens, or API secrets.
-   Do not treat AI output as guaranteed factual; students should
    compare it with their source material.
-   Use database constraints and transactions where appropriate.
-   Consider request-size limits because learning material and
    conversation context can become large.

## 11. Scalability and Future Considerations

Potential future improvements---not claims about current
functionality---include:

-   Background jobs for long-running AI requests.
-   AI response caching where safe and appropriate.
-   Rate limiting and usage monitoring.
-   Database indexes and query optimization as data volume grows.
-   Automated tests for authentication, data isolation, and AI service
    behavior.
-   Versioned prompts and evaluation datasets for measuring output
    quality.
-   A separate API/backend service if the application outgrows a single
    Streamlit deployment.

## 12. Known Design Constraints

-   AI responses depend on an external provider and network
    availability.
-   Model output may be incorrect or inconsistent.
-   Large learning materials and conversation histories can exceed
    provider context or request limits.
-   Streamlit reruns require careful state handling to avoid duplicate
    actions or confusing UI refreshes.
-   The current application is designed as a student-focused learning
    tool, not a high-scale multi-tenant enterprise platform.

## 13. Glossary

  -----------------------------------------------------------------------
  Term                                Meaning
  ----------------------------------- -----------------------------------
  Subject                             Top-level category, such as DAA or
                                      FLAT

  Module                              A group of related learning units
                                      within a subject

  Learning Unit (LU)                  A specific topic and its source
                                      learning material

  LLM                                 Large Language Model

  MCQ                                 Multiple-Choice Question

  ORM                                 Object-Relational Mapper;
                                      SQLAlchemy maps Python objects to
                                      relational data

  Neon                                Managed cloud platform for
                                      PostgreSQL
  -----------------------------------------------------------------------
