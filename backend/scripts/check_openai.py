"""Check the configured OpenAI key with one short chat completion."""

import sys

from openai import APIConnectionError, APIStatusError, OpenAI

from app.core.config import settings


def main() -> int:
    if not settings.openai_api_key or not settings.openai_api_key.strip():
        print("Set OPENAI_API_KEY in the environment or the repository root .env.", file=sys.stderr)
        return 1

    try:
        with OpenAI(api_key=settings.openai_api_key, timeout=15.0, max_retries=0) as client:
            response = client.chat.completions.create(
                model=settings.openai_model,
                messages=[{"role": "user", "content": "Reply with exactly the word pong."}],
                max_completion_tokens=16,
            )
    except APIConnectionError:
        print("Could not connect to OpenAI or the request timed out.", file=sys.stderr)
        return 1
    except APIStatusError as error:
        # OpenAI error messages can include fragments of the API key.
        print(f"OpenAI returned HTTP {error.status_code}.", file=sys.stderr)
        return 1

    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        print("OpenAI returned no text.", file=sys.stderr)
        return 1

    print(f"OpenAI ({response.model}) returned: {content.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
