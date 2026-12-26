import json
import random
import re
from difflib import SequenceMatcher

from services.ai_service import get_ai_response_async

LETTERS = ["A", "B", "C", "D"]
MAX_ATTEMPTS = 3
TOKENS_PER_QUESTION = 700
MAX_NOTES_CHARS = 6000
SIMILARITY_LIMIT = 0.80

# Options that make a question ambiguous or break option shuffling
_BAD_OPTION = re.compile(
    r"^(all of the above|none of the above|both\s+[a-d]\s*(and|&)\s*[a-d]|[a-d]\s*(and|&)\s*[a-d])\.?$",
    re.IGNORECASE,
)

# References to option letters break after shuffling
_LETTER_REF = re.compile(r"\b(option|choice|answer)\s+\(?[A-D]\)?\b", re.IGNORECASE)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def _extract_json(response):
    """Pull the first JSON object out of the model response."""

    if not isinstance(response, str) or not response.strip():
        raise ValueError("Empty response from AI.")

    text = response.strip()
    start = text.find("{")

    if start == -1:
        raise ValueError("No valid JSON found.")

    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Response was not valid JSON (possibly cut off): {error}"
        )

    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object.")

    return data


def _normalize(text):
    return " ".join(text.lower().split())


def _validate_questions(data, expected_count):
    """Validate and clean the questions. Returns a list of clean dicts."""

    questions = data.get("questions")

    if not isinstance(questions, list) or len(questions) != expected_count:
        raise ValueError(f"Expected exactly {expected_count} questions.")

    cleaned = []
    seen = []

    for index, item in enumerate(questions, start=1):
        label = f"Question {index}"

        if not isinstance(item, dict):
            raise ValueError(f"{label}: invalid format.")

        if not {"question", "options", "correct_answer", "explanation"}.issubset(item):
            raise ValueError(f"{label}: missing required fields.")

        # --- question text ---
        text = item["question"]

        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{label}: question text is empty.")

        text = text.strip()

        normalized = _normalize(text)

        for earlier in seen:
            if SequenceMatcher(None, normalized, earlier).ratio() > SIMILARITY_LIMIT:
                raise ValueError(f"{label}: duplicate or near-duplicate question.")

        seen.append(normalized)

        # --- options ---
        raw_options = item["options"]

        if not isinstance(raw_options, dict):
            raise ValueError(f"{label}: invalid options format.")

        options = {}

        for key, value in raw_options.items():

            if not isinstance(key, str):
                raise ValueError(f"{label}: invalid option key.")

            options[key.strip().upper()] = value

        if set(options) != set(LETTERS):
            raise ValueError(f"{label}: needs exactly four options A, B, C, D.")

        for key, value in options.items():

            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label}: option {key} is empty.")

            options[key] = value.strip()

            if _BAD_OPTION.match(options[key]):
                raise ValueError(
                    f"{label}: 'all/none of the above' or 'both X and Y' style options are not allowed."
                )

        if len({_normalize(v) for v in options.values()}) != 4:
            raise ValueError(f"{label}: options must all be different.")

        # --- correct answer ---
        correct = item["correct_answer"]

        correct = correct.strip().upper() if isinstance(correct, str) else ""

        if correct not in LETTERS:
            raise ValueError(f"{label}: invalid correct answer.")

        # --- explanation ---
        explanation = item["explanation"]

        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError(f"{label}: explanation is empty.")

        explanation = explanation.strip()

        if _LETTER_REF.search(explanation) or _LETTER_REF.search(text):
            raise ValueError(
                f"{label}: must not refer to option letters in the question or explanation."
            )

        cleaned.append(
            {
                "question": text,
                "options": options,
                "correct_answer": correct,
                "explanation": explanation,
            }
        )

    return cleaned


def _shuffle_options(questions):
    """
    Randomise option positions so the correct answer is not biased
    towards one letter (LLMs love putting answers on B or C).
    """

    shuffled = []

    for q in questions:

        correct_text = q["options"][q["correct_answer"]]
        texts = [q["options"][letter] for letter in LETTERS]

        random.shuffle(texts)

        new_options = dict(zip(LETTERS, texts))
        new_correct = LETTERS[texts.index(correct_text)]

        shuffled.append(
            {
                "question": q["question"],
                "options": new_options,
                "correct_answer": new_correct,
                "explanation": q["explanation"],
            }
        )

    return shuffled


# ----------------------------------------------------------------------
# ASYNCHRONOUS ANSWER VERIFICATION
# ----------------------------------------------------------------------

async def _verify_answers(subject, topic, content, questions):
    """
    Optional second pass: a fresh call answers every question using only the
    LU, WITHOUT seeing the answer key. Any mismatch means the question is
    wrong, ambiguous, or not supported by the LU.
    """

    blocks = []

    for number, q in enumerate(questions, start=1):

        opts = "\n".join(
            f"{letter}. {q['options'][letter]}" for letter in LETTERS
        )

        blocks.append(f"Q{number}. {q['question']}\n{opts}")

    quiz_text = "\n\n".join(blocks)

    prompt = f"""
You are checking an exam. Answer each question using ONLY the Learning Unit below.

Subject: {subject}
Topic: {topic}

LEARNING UNIT:
{content}

QUESTIONS:
{quiz_text}

For each question give the single option letter that the Learning Unit supports.
If no option is clearly correct, or more than one could be correct, answer "X".

Return ONLY valid JSON, no other text:
{{"answers": ["A", "C", "B"]}}
The list must have exactly {len(questions)} items, in question order.
"""

    response = await get_ai_response_async(
        prompt,
        max_tokens=300,
        json_mode=True
    )

    data = _extract_json(response)
    answers = data.get("answers")

    if not isinstance(answers, list) or len(answers) != len(questions):
        raise ValueError("Answer check returned an invalid result.")

    wrong = [
        number
        for number, (given, q) in enumerate(zip(answers, questions), start=1)
        if str(given).strip().upper() != q["correct_answer"]
    ]

    if wrong:
        raise ValueError(
            "Answer check failed for question(s) "
            + ", ".join(str(n) for n in wrong)
            + " (wrong key, ambiguous, or not supported by the Learning Unit)."
        )


# ----------------------------------------------------------------------
# PROMPT BUILDER
# ----------------------------------------------------------------------

def _build_prompt(subject, module, topic, content, notes_block, count, feedback):

    feedback_block = ""

    if feedback:
        feedback_block = f"""
IMPORTANT - YOUR PREVIOUS ATTEMPT WAS REJECTED:
Reason: {feedback}
Fix this problem and follow every rule below.
"""

    return f"""
You are an experienced exam-setter writing MCQs for a Learning Unit (LU) quiz.

Generate exactly {count} MCQs using ONLY the Learning Unit below.
{feedback_block}
CONTEXT:
Subject: {subject}
Module: {module}
Topic: {topic}

ORIGINAL LEARNING UNIT (SINGLE SOURCE OF TRUTH):
{content}
{notes_block}
SOURCE RULES:
1. Every question, correct answer and explanation must be supported by the LU.
2. Do not use outside knowledge, assumptions, invented facts or unsupported examples.
3. You may reword, combine related ideas and use new small scenarios,
   as long as the answer is directly supported by the LU.
4. If something is not in the LU, do not ask about it.
5. If the LU only mentions an upcoming topic by name, do not ask about its details.

QUESTION DESIGN:
1. Each question must test a DIFFERENT concept. Spread questions across the whole LU.
2. Difficulty mix: about 40% easy, 40% medium, 20% hard.
3. Mix question styles:
   - understanding a concept in your own words
   - applying a concept to a new small situation
   - "why does this fail / which condition is violated" reasoning
   - telling apart two concepts that are easy to confuse
   - a numerical or step-by-step trace, ONLY if the LU contains such examples
4. Do not copy LU sentences word for word. Test understanding, not memorised text.
5. Questions must stand alone. Never write "according to the LU", "the passage",
   "the notes" or "the text".
6. Avoid "which is NOT correct" wording unless it is clearly unambiguous.

OPTION RULES:
1. Exactly four options (A, B, C, D) and exactly ONE correct option.
2. Wrong options must be plausible: build them from common misconceptions or
   near-miss ideas from the LU, but they must be clearly wrong according to the LU.
3. All options should have similar length and style. The correct option must not
   stand out because it is longer or more detailed.
4. Never use "All of the above", "None of the above" or "Both A and B" style options.
5. Do not always place the correct answer at the same letter.

EXPLANATION RULES:
1. 2 to 4 simple sentences.
2. Say why the correct answer is right AND why the most tempting wrong option fails.
3. For numerical or step-by-step questions, show the key working.
4. Never mention option letters (like "Option A") in questions or explanations.
5. Use only facts from the LU.

SELF-CHECK (do silently, do not show it):
Solve each question using only the LU. Confirm exactly one option is correct,
the other three are wrong, and the explanation matches the answer.
Rewrite any question that fails this check.

OUTPUT:
Return ONLY valid JSON. No Markdown, no code fences, no extra text.

{{
    "questions": [
        {{
            "question": "Question text",
            "options": {{
                "A": "Option A",
                "B": "Option B",
                "C": "Option C",
                "D": "Option D"
            }},
            "correct_answer": "A",
            "explanation": "Short explanation based on the Learning Unit."
        }}
    ]
}}
"""


# ----------------------------------------------------------------------
# ASYNCHRONOUS PUBLIC FUNCTION
# ----------------------------------------------------------------------

async def generate_questions(
    subject,
    module,
    topic,
    content,
    study_notes=None,
    num_questions=5,
    use_study_notes=False,
    verify=False,
):
    """
    Generate MCQs for a Learning Unit asynchronously.

    use_study_notes: send (trimmed) study notes as supporting reference.
    verify: run a second asynchronous AI pass that checks the answer key.
    """

    notes_block = ""

    if use_study_notes and isinstance(study_notes, str) and study_notes.strip():

        notes_block = (
            "\nSTUDY NOTES (SUPPORTING REFERENCE ONLY - never use information "
            "that is not in the original LU):\n"
            f"{study_notes.strip()[:MAX_NOTES_CHARS]}\n"
        )

    max_tokens = TOKENS_PER_QUESTION * num_questions
    last_error = "Unknown error."

    for attempt in range(1, MAX_ATTEMPTS + 1):

        feedback = last_error if attempt > 1 else None

        prompt = _build_prompt(
            subject,
            module,
            topic,
            content,
            notes_block,
            num_questions,
            feedback
        )

        try:

            # JSON mode makes the model return valid JSON, so fewer retries
            response = await get_ai_response_async(
                prompt,
                max_tokens=max_tokens,
                json_mode=True
            )

            data = _extract_json(response)

            questions = _validate_questions(data, num_questions)

            if verify:
                await _verify_answers(
                    subject,
                    topic,
                    content,
                    questions
                )

            return _shuffle_options(questions)

        except (ValueError, TypeError, KeyError) as error:

            # Shows in the terminal how often the quiz had to be retried
            print(f"Quiz attempt {attempt} rejected: {error}")

            last_error = str(error)

    raise ValueError(
        f"Could not generate valid questions after {MAX_ATTEMPTS} attempts: {last_error}"
    )