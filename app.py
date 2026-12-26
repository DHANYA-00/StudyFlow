import asyncio
import time

import streamlit as st
from collections import defaultdict

from ui.styles import load_css

from ui.auth_view import (
    render_auth_page,
    set_auth_cookie,
    delete_auth_cookie,
    get_auth_cookie
)

from database.db import init_db
from database.operations import (
    add_topic,
    get_all_topics,
    update_learning_status,
    delete_topic,
    save_study_note,
    get_topic_notes
)
from database.auth import (
    register_user,
    login_user,
    create_auth_session,
    validate_auth_session,
    revoke_auth_session
)

from modules.notes.notes_service import generate_study_notes
from modules.notes.qa_service import answer_question
from modules.quizzes.quiz_service import generate_questions


# --------------------------------------------------
# INITIALIZATION
# --------------------------------------------------

st.set_page_config(
    page_title="StudyFlow",
    page_icon="📚",
    layout="wide"
)

load_css()


@st.cache_resource
def initialize_database():
    init_db()


initialize_database()


# --------------------------------------------------
# DATA CACHE
# --------------------------------------------------

@st.cache_data(ttl=600, show_spinner=False)
def cached_topics(uid):
    return get_all_topics(uid)


@st.cache_data(ttl=600, show_spinner=False)
def cached_notes(topic_id, uid):
    return get_topic_notes(topic_id, uid)


def clear_data_cache():
    cached_topics.clear()
    cached_notes.clear()


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

# After logout: remove the old cookie from the browser.
logout_cookie_cleared = st.session_state.pop(
    "clear_cookie_pending",
    False
)

if logout_cookie_cleared:
    delete_auth_cookie()

if "current_user" not in st.session_state:
    st.session_state.current_user = None


# Restore the login from the browser cookie.
# Skip restoration on the immediate logout rerun to avoid reusing stale
# component state before the browser has processed cookie deletion.
if (
    st.session_state.current_user is None
    and not logout_cookie_cleared
):

    saved_token = get_auth_cookie()

    # The component initially returns None while its JavaScript runs.
    # setStateValue() triggers a rerun with the cookie value.
    if saved_token is None:
        st.info("Checking your saved login...")
        st.stop()

    if saved_token:
        try:
            restored_user = validate_auth_session(saved_token)

            if restored_user:
                st.session_state.current_user = restored_user
                st.session_state.auth_token = saved_token

        except Exception:
            st.error(
                "Unable to restore your login. Please refresh the page."
            )
            st.stop()


# Show the login / sign-up page if nobody is logged in.
if st.session_state.current_user is None:

    render_auth_page(
        login_user,
        register_user,
        create_auth_session
    )

    st.stop()


# Save the "remember me" cookie (runs once, right after login).
pending_token = st.session_state.pop("pending_cookie_token", None)

if pending_token:
    set_auth_cookie(pending_token)


user_id = st.session_state.current_user["id"]


# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "current_view" not in st.session_state:
    st.session_state.current_view = "Dashboard"

if "selected_topic_id" not in st.session_state:
    st.session_state.selected_topic_id = None

if "scroll_target" not in st.session_state:
    st.session_state.scroll_target = None


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def open_dashboard():
    st.session_state.current_view = "Dashboard"
    st.session_state.selected_topic_id = None
    st.session_state.scroll_target = None


def open_start_learning():
    st.session_state.current_view = "Start Learning"
    st.session_state.selected_topic_id = None
    st.session_state.scroll_target = None


def open_topic(topic_id):
    st.session_state.current_view = "Learning"
    st.session_state.selected_topic_id = topic_id
    st.session_state.scroll_target = "learning-unit-start"


def build_tree(topics):
    """
    Group topics as {subject: {module: [topics]}}
    using one database result instead of many queries.
    """
    tree = defaultdict(lambda: defaultdict(list))

    for topic in sorted(
        topics,
        key=lambda t: t["title"].casefold()
    ):
        module_name = topic["module"] or "Unassigned Module"
        tree[topic["subject"]][module_name].append(topic)

    return tree


def save_learning_unit(form_no, user_id):
    """
    Save a Learning Unit using a form callback.
    A successful save creates a fresh form on the next render.
    """

    subject_name = st.session_state.get(
        f"new_subject_{form_no}", ""
    ).strip()

    module_name = st.session_state.get(
        f"new_module_{form_no}", ""
    ).strip()

    topic_name = st.session_state.get(
        f"new_title_{form_no}", ""
    ).strip()

    content = st.session_state.get(
        f"new_content_{form_no}", ""
    ).strip()

    if not all([
        subject_name,
        module_name,
        topic_name,
        content
    ]):
        st.session_state.save_lu_error = (
            "Please fill in all four fields."
        )
        return

    try:

        result = add_topic(
            subject_name,
            module_name,
            topic_name,
            content,
            user_id
        )

        clear_data_cache()

        st.session_state.add_form_no = form_no + 1

        st.session_state.save_lu_success = result["message"]
        st.session_state.save_lu_error = None

    except Exception as e:

        st.session_state.save_lu_error = (
            f"Unable to save Learning Unit: {e}"
        )


async def stream_study_notes(
    subject,
    module,
    topic,
    content,
    subject_type
):
    """
    Generate study notes using the asynchronous AI service
    and yield the response chunks to Streamlit.
    """

    notes_stream = await generate_study_notes(
        subject=subject,
        module=module,
        topic=topic,
        content=content,
        subject_type=subject_type,
        stream=True
    )

    async for chunk in notes_stream:
        yield chunk


def scroll_to_anchor(anchor_id):
    """
    Scroll to a specific section after the fragment has rendered.
    The anchor is an explicit HTML element in the Learning page.
    """

    st.components.v1.html(
        f"""
        <script>
        const parentWindow = window.parent;
        const parentDocument = parentWindow.document;
        const targetId = "{anchor_id}";

        function scrollToTarget() {{
            const target = parentDocument.getElementById(targetId);

            if (target) {{
                target.scrollIntoView({{
                    behavior: "instant",
                    block: "start"
                }});
                return true;
            }}

            return false;
        }}

        requestAnimationFrame(() => {{
            scrollToTarget();

            requestAnimationFrame(() => {{
                scrollToTarget();
            }});
        }});

        setTimeout(scrollToTarget, 150);
        setTimeout(scrollToTarget, 350);
        setTimeout(scrollToTarget, 650);
        </script>
        """,
        height=0
    )


# --------------------------------------------------
# MAIN APPLICATION
# --------------------------------------------------

@st.fragment
def render_application():

    # ----------------------------------------------
    # LOAD DATA
    # ----------------------------------------------

    all_topics = cached_topics(user_id)
    tree = build_tree(all_topics)

    # ----------------------------------------------
    # SIDEBAR NAVIGATION
    # ----------------------------------------------

    st.sidebar.title("📚 StudyFlow")

    st.sidebar.caption(
        f"Logged in as: {st.session_state.current_user['email']}"
    )

    if st.sidebar.button(
        "🚪 Logout",
        use_container_width=True
    ):

        # Revoke the saved login session in the database.
        token = st.session_state.get("auth_token")

        if token:
            try:
                revoke_auth_session(token)
            except Exception:
                pass

        # Reset the session and remove the browser cookie on the next run.
        st.session_state.clear()
        st.session_state.clear_cookie_pending = True

        st.rerun()

    if st.sidebar.button(
        "🏠 Dashboard",
        use_container_width=True
    ):
        open_dashboard()
        st.rerun(scope="fragment")

    if st.sidebar.button(
        "➕ Start Learning",
        use_container_width=True
    ):
        open_start_learning()
        st.rerun(scope="fragment")

    st.sidebar.divider()

    st.sidebar.subheader("My Learning Units")

    if not tree:

        st.sidebar.caption("No Learning Units added yet.")

    else:

        selected_topic_id = st.session_state.selected_topic_id

        for subject_name in sorted(tree, key=str.casefold):

            modules = tree[subject_name]

            subject_is_selected = any(
                topic["id"] == selected_topic_id
                for module_topics in modules.values()
                for topic in module_topics
            )

            with st.sidebar.expander(
                f"📚 {subject_name}",
                expanded=subject_is_selected
            ):

                for module_name in sorted(
                    modules,
                    key=str.casefold
                ):

                    module_topics = modules[module_name]

                    module_is_selected = any(
                        topic["id"] == selected_topic_id
                        for topic in module_topics
                    )

                    with st.expander(
                        f"📂 {module_name}",
                        expanded=module_is_selected
                    ):

                        for topic in module_topics:

                            status_code = {
                                "Completed": "done",
                                "Partially Completed": "partial",
                                "Not Completed": "none"
                            }.get(
                                topic.get("learning_status"),
                                "none"
                            )

                            sel = (
                                " lu-sel"
                                if topic["id"] == selected_topic_id
                                else ""
                            )

                            st.markdown(
                                f'<span class="lu-marker lu-{status_code}{sel}"></span>',
                                unsafe_allow_html=True
                            )

                            st.button(
                                topic["title"],
                                key=f"lu_{topic['id']}",
                                use_container_width=True,
                                on_click=open_topic,
                                args=(topic["id"],)
                            )

    # ----------------------------------------------
    # MAIN CONTENT
    # ----------------------------------------------

    st.title("📚 StudyFlow")

    # ==============================================
    # DASHBOARD
    # ==============================================

    if st.session_state.current_view == "Dashboard":

        st.header("Your Learning Dashboard")

        topics = all_topics

        total_topics = len(topics)

        completed = sum(
            1 for topic in topics
            if topic["learning_status"] == "Completed"
        )

        partially_completed = sum(
            1 for topic in topics
            if topic["learning_status"] == "Partially Completed"
        )

        not_completed = sum(
            1 for topic in topics
            if topic["learning_status"] == "Not Completed"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Total LUs", total_topics)
        col2.metric("Completed", completed)
        col3.metric("Partially Completed", partially_completed)
        col4.metric("Not Completed", not_completed)

        st.divider()

        st.subheader("Subject-wise Progress")

        if not topics:

            st.info(
                "You haven't added any Learning Units yet. "
                "Click Start Learning to add your first LU."
            )

        else:

            for subject_name in sorted(
                tree,
                key=str.casefold
            ):

                subject_topics = [
                    topic
                    for module_topics in tree[subject_name].values()
                    for topic in module_topics
                ]

                subject_total = len(subject_topics)

                subject_completed = sum(
                    1 for topic in subject_topics
                    if topic["learning_status"] == "Completed"
                )

                subject_partial = sum(
                    1 for topic in subject_topics
                    if topic["learning_status"] == "Partially Completed"
                )

                subject_not_completed = sum(
                    1 for topic in subject_topics
                    if topic["learning_status"] == "Not Completed"
                )

                with st.container(border=True):

                    st.subheader(subject_name)

                    col1, col2, col3 = st.columns(3)

                    col1.metric("Completed", subject_completed)
                    col2.metric("Partially Completed", subject_partial)
                    col3.metric("Not Completed", subject_not_completed)

                    st.progress(
                        subject_completed / subject_total,
                        text=f"{subject_completed}/{subject_total} LUs completed"
                    )

    # ==============================================
    # START LEARNING
    # ==============================================

    elif st.session_state.current_view == "Start Learning":

        st.header("Start Learning")

        st.write(
            "Add your subject, module, Learning Unit and its content."
        )

        form_no = st.session_state.get("add_form_no", 0)

        with st.form(f"add_topic_form_{form_no}"):

            subject_name = st.text_input(
                "Subject Name",
                placeholder="Example: DAA Theory",
                key=f"new_subject_{form_no}"
            )

            module_name = st.text_input(
                "Module Name",
                placeholder="Example: Module 1",
                key=f"new_module_{form_no}"
            )

            topic_name = st.text_input(
                "Learning Unit Name",
                placeholder="Example: Divide and Conquer",
                key=f"new_title_{form_no}"
            )

            content = st.text_area(
                "Paste Learning Unit Content",
                height=300,
                placeholder="Paste your LU content here...",
                key=f"new_content_{form_no}"
            )

            st.form_submit_button(
                "Save Learning Unit",
                on_click=save_learning_unit,
                args=(form_no, user_id)
            )

        if st.session_state.get("save_lu_success"):

            st.success(
                st.session_state.save_lu_success
            )

            st.session_state.save_lu_success = None

        if st.session_state.get("save_lu_error"):

            st.error(
                st.session_state.save_lu_error
            )

            st.session_state.save_lu_error = None

    # ==============================================
    # SELECTED LEARNING UNIT
    # ==============================================

    elif st.session_state.current_view == "Learning":

        selected_id = st.session_state.selected_topic_id

        selected_topic = next(
            (
                topic for topic in all_topics
                if topic["id"] == selected_id
            ),
            None
        )

        if selected_topic is None:

            st.warning(
                "Learning Unit not found. "
                "Please select an LU from the sidebar."
            )

        else:

            # Anchor: beginning of the selected Learning Unit
            st.markdown(
                '<div id="learning-unit-start"></div>',
                unsafe_allow_html=True
            )

            # --------------------------------------
            # LEARNING UNIT TITLE
            # --------------------------------------

            st.header(selected_topic["title"])

            st.caption(
                f"{selected_topic['subject']} "
                f" / {selected_topic['module']}"
            )

            # --------------------------------------
            # DELETE LEARNING UNIT
            # --------------------------------------

            with st.popover("🗑️ Delete"):

                st.warning(
                    "This deletes the Learning Unit and its saved notes. "
                    "It cannot be undone."
                )

                if st.button(
                    "Yes, delete",
                    key=f"confirm_yes_{selected_id}",
                    type="primary"
                ):

                    try:

                        delete_topic(selected_id, user_id)

                        clear_data_cache()

                        open_dashboard()

                        st.rerun(scope="fragment")

                    except Exception as e:

                        st.error(
                            f"Unable to delete Learning Unit: {e}"
                        )

            st.divider()

            # --------------------------------------
            # ORIGINAL CONTENT
            # --------------------------------------

            with st.expander("View Original Learning Unit Content"):

                st.write(selected_topic["content"])

            # --------------------------------------
            # LEARNING STATUS
            # --------------------------------------

            st.subheader("Learning Status")

            current_status = selected_topic.get(
                "learning_status",
                "Not Completed"
            )

            status_options = [
                ("Not Completed", "🔴 Not Completed"),
                ("Partially Completed", "🟡 Partial"),
                ("Completed", "🟢 Completed"),
            ]

            status_cols = st.columns(
                [1, 1, 1, 2],
                gap="small"
            )

            for col, (value, label) in zip(
                status_cols,
                status_options
            ):

                if col.button(
                    label,
                    key=f"status_{value}_{selected_id}",
                    use_container_width=True,
                    type="primary" if value == current_status else "secondary"
                ):

                    update_learning_status(
                        selected_id,
                        value,
                        user_id
                    )

                    clear_data_cache()

                    st.rerun(scope="fragment")

            st.divider()

            # --------------------------------------
            # AI STUDY NOTES
            # --------------------------------------

            st.subheader("🤖 Learn with AI")

            subject_type = st.selectbox(
                "Subject Type",
                ["Technical", "Non-Technical"],
                key=f"subject_type_{selected_id}"
            )

            if st.button(
                "Generate Study Notes",
                key=f"generate_notes_{selected_id}"
            ):

                try:

                    start_time = time.perf_counter()

                    notes = st.write_stream(
                        stream_study_notes(
                            subject=selected_topic["subject"],
                            module=selected_topic["module"],
                            topic=selected_topic["title"],
                            content=selected_topic["content"],
                            subject_type=subject_type
                        )
                    )

                    save_study_note(
                        selected_id,
                        notes,
                        user_id
                    )

                    clear_data_cache()

                    st.toast(
                        f"Notes ready in "
                        f"{time.perf_counter() - start_time:.0f} seconds"
                    )

                    st.session_state.scroll_target = "study-notes-start"

                    st.rerun(scope="fragment")

                except Exception as e:

                    st.error(
                        f"Unable to generate study notes: {e}"
                    )

            # --------------------------------------
            # DISPLAY SAVED NOTES
            # --------------------------------------

            st.divider()

            # Anchor: beginning of the saved study notes section
            st.markdown(
                '<div id="study-notes-start"></div>',
                unsafe_allow_html=True
            )

            st.subheader("Your Study Notes")

            previous_notes = cached_notes(
                selected_id,
                user_id
            )

            if not previous_notes:

                latest_notes = None

                st.info(
                    "No study notes generated yet. "
                    "Click Generate Study Notes to begin."
                )

            else:

                latest_notes = previous_notes[0]["content"]

                st.markdown(latest_notes)

            # --------------------------------------
            # UNDERSTANDING CHECK
            # --------------------------------------

            st.divider()

            # Anchor: beginning of the quiz section
            st.markdown(
                '<div id="quiz-start"></div>',
                unsafe_allow_html=True
            )

            st.subheader("📝 Understanding Check")

            st.write(
                "Test your understanding of this Learning Unit "
                "with five multiple-choice questions."
            )

            quiz_key = f"quiz_{selected_id}"

            if quiz_key not in st.session_state:
                st.session_state[quiz_key] = None

            if latest_notes:

                if st.button(
                    "Generate 5 Questions",
                    key=f"generate_quiz_{selected_id}"
                ):

                    try:

                        with st.spinner("Preparing your questions..."):

                            questions = asyncio.run(
                                generate_questions(
                                    subject=selected_topic["subject"],
                                    module=selected_topic["module"],
                                    topic=selected_topic["title"],
                                    content=selected_topic["content"],
                                    study_notes=latest_notes
                                )
                            )

                            st.session_state[quiz_key] = questions

                            for i in range(5):

                                answer_key = (
                                    f"answer_{selected_id}_{i}"
                                )

                                st.session_state.pop(
                                    answer_key,
                                    None
                                )

                        st.session_state.scroll_target = "quiz-start"

                        st.rerun(scope="fragment")

                    except Exception as error:

                        st.error(
                            f"Unable to generate questions: {error}"
                        )

            else:

                st.info(
                    "Generate your study notes first to unlock the questions."
                )

            # --------------------------------------
            # DISPLAY QUESTIONS
            # --------------------------------------

            questions = st.session_state[quiz_key]

            if questions:

                st.write(
                    "Select an option for each question."
                )

                for index, quiz_question in enumerate(questions):

                    st.markdown(
                        f"### Question {index + 1}"
                    )

                    st.markdown(
                        quiz_question["question"]
                    )

                    answer_key = (
                        f"answer_{selected_id}_{index}"
                    )

                    selected_answer = st.radio(
                        "Choose your answer:",
                        options=["A", "B", "C", "D"],
                        index=None,
                        format_func=lambda option, q=quiz_question: (
                            f"{option}. {q['options'][option]}"
                        ),
                        key=answer_key
                    )

                    if selected_answer is not None:

                        correct_answer = (
                            quiz_question["correct_answer"]
                        )

                        if selected_answer == correct_answer:

                            st.success("Correct! 🎉")

                        else:

                            st.error(
                                "Incorrect. Let's understand the correct answer."
                            )

                            st.markdown(
                                f"**Correct answer: {correct_answer}. "
                                f"{quiz_question['options'][correct_answer]}**"
                            )

                        st.markdown("**Explanation:**")

                        st.markdown(
                            quiz_question["explanation"]
                        )

                    st.divider()

            # --------------------------------------
            # ASK AI
            # --------------------------------------

            st.divider()

            st.subheader("💬 Ask Your Teacher")

            st.write(
                "Still confused? Ask follow-up questions about this LU."
            )

            chat_key = f"chat_history_{selected_id}"

            if chat_key not in st.session_state:
                st.session_state[chat_key] = []

            for message in st.session_state[chat_key]:

                with st.chat_message(message["role"]):

                    st.markdown(message["content"])

            user_question = st.chat_input(
                "Ask something about this Learning Unit..."
            )

            if user_question:

                st.session_state[chat_key].append({
                    "role": "user",
                    "content": user_question
                })

                try:

                    with st.spinner("Your teacher is thinking..."):

                        current_notes = get_topic_notes(
                            selected_id,
                            user_id
                        )

                        latest_chat_notes = (
                            current_notes[0]["content"]
                            if current_notes
                            else "No study notes generated yet."
                        )

                        history = "\n".join(
                            f"{message['role']}: {message['content']}"
                            for message in st.session_state[chat_key][:-1]
                        )

                        response = asyncio.run(
                            answer_question(
                                subject=selected_topic["subject"],
                                topic=selected_topic["title"],
                                original_content=selected_topic["content"],
                                study_notes=latest_chat_notes,
                                chat_history=history,
                                question=user_question
                            )
                        )

                    st.session_state[chat_key].append({
                        "role": "assistant",
                        "content": response
                    })

                    st.rerun(scope="fragment")

                except Exception as e:

                    st.error(
                        f"Unable to answer your question: {e}"
                    )

            # --------------------------------------
            # CLEAR CONVERSATION
            # --------------------------------------

            if st.session_state[chat_key]:

                if st.button(
                    "Clear Conversation",
                    key=f"clear_chat_{selected_id}"
                ):

                    st.session_state[chat_key] = []

                    st.rerun(scope="fragment")

            # --------------------------------------
            # SCROLL TO REQUESTED SECTION
            # --------------------------------------

            requested_scroll = st.session_state.pop(
                "scroll_target",
                None
            )

            if requested_scroll:
                scroll_to_anchor(requested_scroll)


# --------------------------------------------------
# RENDER APPLICATION
# --------------------------------------------------

render_application()