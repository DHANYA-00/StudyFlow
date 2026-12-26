import time

from groq import Groq, AsyncGroq, BadRequestError
from config.settings import GROQ_API_KEY, GROQ_MODEL


# --------------------------------------------------
# CLIENT INITIALIZATION
# --------------------------------------------------

# Reuse the synchronous client throughout the application
_client = None


def _get_client():

    global _client

    if not GROQ_API_KEY:
        raise ValueError("Groq API key is missing. Check your .env file.")

    if _client is None:
        _client = Groq(api_key=GROQ_API_KEY, timeout=90.0)

    return _client


# --------------------------------------------------
# MODEL SETTINGS
# --------------------------------------------------

def _speed_options():
    """
    Extra settings that make some models faster.
    gpt-oss models "think" before answering; low effort thinks less.
    """

    if "gpt-oss" in (GROQ_MODEL or "").lower():
        return {"extra_body": {"reasoning_effort": "low"}}

    return {}


# --------------------------------------------------
# SYNCHRONOUS AI RESPONSE
# --------------------------------------------------

def get_ai_response(prompt, max_tokens=4000, json_mode=False):
    """
    Get the full answer synchronously.

    Kept temporarily for existing service modules.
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

    print("\n--- Groq Performance (Sync) ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")

    if usage:
        print(f"Prompt tokens: {usage.prompt_tokens}")
        print(f"Completion tokens: {usage.completion_tokens}")

    print("-------------------------------\n")

    return response.choices[0].message.content


# --------------------------------------------------
# ASYNCHRONOUS AI RESPONSE
# --------------------------------------------------

async def get_ai_response_async(prompt, max_tokens=4000, json_mode=False):
    """
    Get the full answer asynchronously.

    await allows Python's event loop to manage other
    asynchronous tasks while waiting for Groq's response.
    """

    if not GROQ_API_KEY:
        raise ValueError("Groq API key is missing. Check your .env file.")

    request = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
        **_speed_options()
    }

    if json_mode:
        request["response_format"] = {"type": "json_object"}

    start_time = time.perf_counter()

    async with AsyncGroq(
        api_key=GROQ_API_KEY,
        timeout=90.0
    ) as client:

        try:
            response = await client.chat.completions.create(**request)

        except BadRequestError:

            # This model does not support JSON mode: try again without it
            if not json_mode:
                raise

            request.pop("response_format")
            response = await client.chat.completions.create(**request)

    elapsed = time.perf_counter() - start_time
    usage = response.usage

    print("\n--- Groq Performance (Async) ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")

    if usage:
        print(f"Prompt tokens: {usage.prompt_tokens}")
        print(f"Completion tokens: {usage.completion_tokens}")

    print("--------------------------------\n")

    return response.choices[0].message.content


# --------------------------------------------------
# SYNCHRONOUS STREAMING
# --------------------------------------------------

def stream_ai_response(prompt, max_tokens=4000):
    """
    Stream the answer synchronously.

    Kept temporarily for existing Streamlit functionality.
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

    print("\n--- Groq Streaming (Sync) ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")
    print("-----------------------------\n")


# --------------------------------------------------
# ASYNCHRONOUS STREAMING
# --------------------------------------------------

async def stream_ai_response_async(prompt, max_tokens=4000):
    """
    Stream the answer asynchronously.

    Uses async for to receive response chunks without
    blocking the event loop while waiting for Groq.
    """

    if not GROQ_API_KEY:
        raise ValueError("Groq API key is missing. Check your .env file.")

    start_time = time.perf_counter()

    async with AsyncGroq(
        api_key=GROQ_API_KEY,
        timeout=90.0
    ) as client:

        stream = await client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=max_tokens,
            stream=True,
            **_speed_options()
        )

        async for chunk in stream:

            if not chunk.choices:
                continue

            text = chunk.choices[0].delta.content

            if text:
                yield text

    elapsed = time.perf_counter() - start_time

    print("\n--- Groq Streaming (Async) ---")
    print(f"Model: {GROQ_MODEL}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Time taken: {elapsed:.2f} seconds")
    print("------------------------------\n")