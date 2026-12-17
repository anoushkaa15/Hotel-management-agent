import os

import httpx


def generate(instruction, text, json_mode=False):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        response = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            timeout=20,
            json={
                "system_instruction": {"parts": [{"text": instruction}]},
                "contents": [{"parts": [{"text": text}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json"
                    if json_mode
                    else "text/plain",
                },
            },
        )
        answer = response.raise_for_status().json()["candidates"][0]["content"][
            "parts"
        ][0]["text"]
        return answer.strip() if isinstance(answer, str) else None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None
