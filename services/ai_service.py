import time

from groq import Groq, BadRequestError
from config.settings import GROQ_API_KEY, GROQ_MODEL


# One client for the whole app (creating a new one per call wastes time)
_client = None


def _get_client():

    global _client

    if not GROQ_API_KEY:
        raise ValueError("Groq API key is missing. Check your .env file.")

    if _client is None:
        _client = Groq(api_key=GROQ_API_KEY, timeout=90.0)

    return _client


def _speed_options():
    """
    Extra settings that make some models faster.
    gpt-oss models "think" before answering; low effort thinks less.
    """

    if "gpt-oss" in (GROQ_MODEL or "").lower():
        return {"extra_body": {"reasoning_effort": "low"}}

    return {}


def get_ai_response(prompt, max_tokens=4000, json_mode=False):
    """
    Get the full answer in one go.
    json_mode=True makes the model return valid JSON (used for quizzes).
    """

    client = _get_client()

    request = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
        **_speed_options()
    }

    if json_mode:
        request["response_format"] = {"type": "json_object"}

    start_time = time.perf_counter()

    try:
        response = client.chat.completions.create(**request)

    except BadRequestError:

        # This model does not support JSON mode: try again without it
        if not json_mode:
            raise

        request.pop("response_format")
        response = client.chat.completions.create(**request)

    elapsed = time.perf_counter() - start_time
    usage = response.usage

    print("\n--- Groq Performance ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")

    if usage:
        print(f"Prompt tokens: {usage.prompt_tokens}")
        print(f"Completion tokens: {usage.completion_tokens}")

    print("------------------------\n")

    return response.choices[0].message.content


def stream_ai_response(prompt, max_tokens=4000):
    """
    Yield the answer piece by piece while it is being written,
    so the student sees text after about a second.
    """

    client = _get_client()

    start_time = time.perf_counter()

    stream = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=max_tokens,
        stream=True,
        **_speed_options()
    )

    for chunk in stream:

        if not chunk.choices:
            continue

        text = chunk.choices[0].delta.content

        if text:
            yield text

    elapsed = time.perf_counter() - start_time

    print("\n--- Groq Streaming ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")
    print("----------------------\n")