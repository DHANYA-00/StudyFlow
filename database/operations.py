from database.db import SessionLocal, Subject, Module, Topic, StudyNote
from datetime import datetime
from collections import defaultdict

from sqlalchemy.orm import joinedload


# --------------------------------------------------
# NAME NORMALIZATION
# --------------------------------------------------

def normalize_name(name):
    return " ".join(name.strip().casefold().split())


# --------------------------------------------------
# FIND EXISTING RECORDS
# --------------------------------------------------

def find_subject(db, name, user_id):

    target = normalize_name(name)

    subjects = (
        db.query(Subject)
        .filter(Subject.user_id == user_id)
        .all()
    )

    for subject in subjects:
        if normalize_name(subject.name) == target:
            return subject

    return None


def find_module(db, subject_id, name):

    target = normalize_name(name)

    modules = (
        db.query(Module)
        .filter_by(subject_id=subject_id)
        .all()
    )

    for module in modules:
        if normalize_name(module.name) == target:
            return module

    return None


def find_topic(db, module_id, title):

    target = normalize_name(title)

    topics = (
        db.query(Topic)
        .filter_by(module_id=module_id)
        .all()
    )

    for topic in topics:
        if normalize_name(topic.title) == target:
            return topic

    return None


# --------------------------------------------------
# ADD OR UPDATE A LEARNING UNIT
# --------------------------------------------------

def add_topic(subject_name, module_name, title, content, user_id):

    db = SessionLocal()

    try:

        subject = find_subject(db, subject_name, user_id)

        if not subject:

            subject = Subject(
                name=subject_name.strip(),
                user_id=user_id
            )

            db.add(subject)
            db.flush()

        module = find_module(
            db,
            subject.id,
            module_name
        )

        if not module:

            module = Module(
                subject_id=subject.id,
                name=module_name.strip()
            )

            db.add(module)
            db.flush()

        topic = find_topic(
            db,
            module.id,
            title
        )

        if topic:

            topic.original_content = content
            topic.subject_id = subject.id
            topic.module_id = module.id
            topic.module_name = module.name

            message = "Existing Learning Unit updated successfully!"

        else:

            topic = Topic(
                subject_id=subject.id,
                module_id=module.id,
                module_name=module.name,
                title=title.strip(),
                original_content=content,
                learning_status="Not Completed"
            )

            db.add(topic)

            message = "New Learning Unit saved successfully!"

        db.commit()

        return {
            "id": topic.id,
            "message": message
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# GET ALL SUBJECTS
# --------------------------------------------------

def get_all_subjects(user_id):

    db = SessionLocal()

    try:

        subjects = (
            db.query(Subject)
            .filter(Subject.user_id == user_id)
            .order_by(Subject.name)
            .all()
        )

        return [
            {
                "id": subject.id,
                "name": subject.name
            }
            for subject in subjects
        ]

    finally:
        db.close()


# --------------------------------------------------
# GET MODULES BELONGING TO A SUBJECT
# --------------------------------------------------

def get_modules_by_subject(subject_id, user_id):

    db = SessionLocal()

    try:

        modules = (
            db.query(Module)
            .join(Subject, Module.subject_id == Subject.id)
            .filter(
                Module.subject_id == subject_id,
                Subject.user_id == user_id
            )
            .order_by(Module.name)
            .all()
        )

        return [
            {
                "id": module.id,
                "name": module.name
            }
            for module in modules
        ]

    finally:
        db.close()


# --------------------------------------------------
# GET LEARNING UNITS BELONGING TO A MODULE
# --------------------------------------------------

def get_topics_by_module(module_id, user_id):

    db = SessionLocal()

    try:

        topics = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                Topic.module_id == module_id,
                Subject.user_id == user_id
            )
            .order_by(Topic.title)
            .all()
        )

        return [
            {
                "id": topic.id,
                "title": topic.title,
                "content": topic.original_content,
                "learning_status": topic.learning_status,
                "last_studied": topic.last_studied_at
            }
            for topic in topics
        ]

    finally:
        db.close()


# --------------------------------------------------
# GET ALL TOPICS
# Subject and module are loaded in the SAME query, so the
# database is asked once instead of once per topic.
# --------------------------------------------------

def get_all_topics(user_id):

    db = SessionLocal()

    try:

        topics = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(Subject.user_id == user_id)
            .options(
                joinedload(Topic.subject),
                joinedload(Topic.module)
            )
            .all()
        )

        return [
            {
                "id": topic.id,
                "subject": topic.subject.name,
                "module": (
                    topic.module.name
                    if topic.module
                    else topic.module_name
                ),
                "title": topic.title,
                "content": topic.original_content,
                "learning_status": topic.learning_status,
                "last_studied": topic.last_studied_at
            }
            for topic in topics
        ]

    finally:
        db.close()


# --------------------------------------------------
# UPDATE LEARNING STATUS
# --------------------------------------------------

def update_learning_status(topic_id, status, user_id):

    allowed_statuses = [
        "Completed",
        "Partially Completed",
        "Not Completed"
    ]

    if status not in allowed_statuses:
        raise ValueError("Invalid learning status")

    db = SessionLocal()

    try:

        topic = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                Topic.id == topic_id,
                Subject.user_id == user_id
            )
            .first()
        )

        if not topic:
            return False

        topic.learning_status = status

        if status == "Completed":
            topic.last_studied_at = datetime.utcnow()

        db.commit()

        return True

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# MARK TOPIC AS STUDIED
# --------------------------------------------------

def mark_topic_studied(topic_id, user_id):

    return update_learning_status(
        topic_id,
        "Completed",
        user_id
    )


# --------------------------------------------------
# GET RECENTLY STUDIED TOPICS
# --------------------------------------------------

def get_recently_studied(user_id):

    db = SessionLocal()

    try:

        topics = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                Subject.user_id == user_id,
                Topic.last_studied_at.isnot(None)
            )
            .options(
                joinedload(Topic.subject),
                joinedload(Topic.module)
            )
            .order_by(Topic.last_studied_at.desc())
            .all()
        )

        return [
            {
                "id": topic.id,
                "subject": topic.subject.name,
                "module": (
                    topic.module.name
                    if topic.module
                    else topic.module_name
                ),
                "title": topic.title,
                "learning_status": topic.learning_status,
                "last_studied": topic.last_studied_at
            }
            for topic in topics
        ]

    finally:
        db.close()


# --------------------------------------------------
# SAVE GENERATED STUDY NOTES
# --------------------------------------------------

def save_study_note(topic_id, content, user_id):

    db = SessionLocal()

    try:

        topic = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                Topic.id == topic_id,
                Subject.user_id == user_id
            )
            .first()
        )

        if not topic:
            return False

        note = StudyNote(
            topic_id=topic_id,
            content=content
        )

        db.add(note)
        db.commit()

        return note.id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# GET NOTES BELONGING TO A TOPIC
# --------------------------------------------------

def get_topic_notes(topic_id, user_id):

    db = SessionLocal()

    try:

        notes = (
            db.query(StudyNote)
            .join(Topic, StudyNote.topic_id == Topic.id)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                StudyNote.topic_id == topic_id,
                Subject.user_id == user_id
            )
            .order_by(StudyNote.created_at.desc())
            .all()
        )

        return [
            {
                "id": note.id,
                "content": note.content,
                "created_at": note.created_at
            }
            for note in notes
        ]

    finally:
        db.close()


# --------------------------------------------------
# GET SUBJECT-WISE DASHBOARD PROGRESS
# --------------------------------------------------

def get_subject_progress(user_id):

    db = SessionLocal()

    try:

        subjects = (
            db.query(Subject)
            .filter(Subject.user_id == user_id)
            .all()
        )

        progress = []

        for subject in subjects:

            topics = (
                db.query(Topic)
                .filter(Topic.subject_id == subject.id)
                .all()
            )

            progress.append({

                "subject": subject.name,

                "total": len(topics),

                "completed": sum(
                    t.learning_status == "Completed"
                    for t in topics
                ),

                "partial": sum(
                    t.learning_status == "Partially Completed"
                    for t in topics
                ),

                "not_completed": sum(
                    t.learning_status == "Not Completed"
                    for t in topics
                )

            })

        return progress

    finally:
        db.close()


# --------------------------------------------------
# CLEAN UP EXISTING CASE-INSENSITIVE DUPLICATES
# RUN ONLY WHEN REQUIRED
# --------------------------------------------------

def cleanup_existing_duplicates(user_id):

    db = SessionLocal()

    try:

        subjects = (
            db.query(Subject)
            .filter(Subject.user_id == user_id)
            .order_by(Subject.id)
            .all()
        )

        subject_groups = defaultdict(list)

        for subject in subjects:
            subject_groups[normalize_name(subject.name)].append(subject)

        merged_subjects = 0
        merged_modules = 0
        merged_topics = 0

        status_priority = {
            "Not Completed": 0,
            "Partially Completed": 1,
            "Completed": 2
        }

        for subject_group in subject_groups.values():

            subject_group.sort(key=lambda s: s.id)

            main_subject = subject_group[0]
            subject_ids = [s.id for s in subject_group]

            merged_subjects += len(subject_group) - 1

            modules = (
                db.query(Module)
                .filter(Module.subject_id.in_(subject_ids))
                .order_by(Module.id)
                .all()
            )

            module_groups = defaultdict(list)

            for module in modules:
                module_groups[normalize_name(module.name)].append(module)

            for module_group in module_groups.values():

                module_group.sort(
                    key=lambda m: (
                        m.subject_id != main_subject.id,
                        m.id
                    )
                )

                main_module = module_group[0]
                module_ids = [m.id for m in module_group]

                merged_modules += len(module_group) - 1

                topics = (
                    db.query(Topic)
                    .filter(Topic.module_id.in_(module_ids))
                    .order_by(Topic.id)
                    .all()
                )

                topic_groups = defaultdict(list)

                for topic in topics:
                    topic_groups[normalize_name(topic.title)].append(topic)

                for topic_group in topic_groups.values():

                    def topic_score(topic):

                        note_count = (
                            db.query(StudyNote)
                            .filter(StudyNote.topic_id == topic.id)
                            .count()
                        )

                        return (
                            topic.module_id == main_module.id,
                            note_count,
                            status_priority.get(topic.learning_status, 0),
                            bool(topic.original_content),
                            -topic.id
                        )

                    topic_group.sort(
                        key=topic_score,
                        reverse=True
                    )

                    main_topic = topic_group[0]

                    if not main_topic.original_content:

                        for duplicate in topic_group[1:]:
                            if duplicate.original_content:
                                main_topic.original_content = duplicate.original_content
                                break

                    main_topic.learning_status = max(
                        (
                            topic.learning_status
                            for topic in topic_group
                        ),
                        key=lambda status: status_priority.get(status, 0)
                    )

                    study_dates = [
                        topic.last_studied_at
                        for topic in topic_group
                        if topic.last_studied_at is not None
                    ]

                    if study_dates:
                        main_topic.last_studied_at = max(study_dates)

                    for duplicate in topic_group[1:]:

                        db.query(StudyNote).filter(
                            StudyNote.topic_id == duplicate.id
                        ).update(
                            {
                                StudyNote.topic_id: main_topic.id
                            },
                            synchronize_session=False
                        )

                        db.delete(duplicate)
                        merged_topics += 1

                    main_topic.subject_id = main_subject.id
                    main_topic.module_id = main_module.id
                    main_topic.module_name = main_module.name

                for duplicate_module in module_group[1:]:
                    db.delete(duplicate_module)

                main_module.subject_id = main_subject.id

            for duplicate_subject in subject_group[1:]:
                db.delete(duplicate_subject)

        db.commit()

        return {
            "merged_subjects": merged_subjects,
            "merged_modules": merged_modules,
            "merged_topics": merged_topics,
            "message": "Duplicate cleanup completed successfully!"
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# DELETE A LEARNING UNIT
# --------------------------------------------------

def delete_topic(topic_id, user_id):

    db = SessionLocal()

    try:

        topic = (
            db.query(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(
                Topic.id == topic_id,
                Subject.user_id == user_id
            )
            .first()
        )

        if not topic:
            return False

        db.delete(topic)
        db.commit()

        return True

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()