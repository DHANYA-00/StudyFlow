from services.ai_service import get_ai_response


if __name__ == "__main__":

    prompt = """
    Explain what an algorithm is in simple language.

    Give:
    1. A short definition
    2. One real-world example
    """

    try:

        response = get_ai_response(prompt)

        print("\nAI RESPONSE:\n")

        print(response)

    except Exception as e:

        print("AI connection failed:")
        print(e)