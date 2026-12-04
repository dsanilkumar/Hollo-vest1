import json

from typing import Protocol

import httpx

from app.core.config import settings

from app.customer.ai.prompts import (
    build_system_prompt
)


class AIProviderError(Exception):
    pass


class RequirementProvider(Protocol):

    def extract(
        self,
        requirement_text: str,
        service_hint: str | None = None
    ) -> dict:
        ...


class GroqProvider:

    API_URL = (
        "https://api.groq.com/openai/v1/chat/completions"
    )

    def extract(
        self,
        requirement_text: str,
        service_hint: str | None = None
    ) -> dict:

        api_key = settings.groq_api_key.get_secret_value()

        if not api_key:
            raise AIProviderError(
                "Groq API key is not configured"
            )

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        user_data = {
            "requirement_text": requirement_text,
            "selected_service": service_hint
        }

        payload = {
            "model": settings.groq_model,

            "messages": [
                {
                    "role": "system",
                    "content": build_system_prompt()
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        user_data,
                        ensure_ascii=False
                    )
                }
            ],

            "temperature": 0.1,

            "max_completion_tokens": 3000,

            "response_format": {
                "type": "json_object"
            }
        }

        try:

            with httpx.Client(
                timeout=settings.ai_timeout_seconds
            ) as client:

                response = client.post(
                    self.API_URL,
                    headers=headers,
                    json=payload
                )

                response.raise_for_status()

                result = response.json()

                content = result["choices"][0]["message"]["content"]

                extracted = json.loads(content)

                if not isinstance(extracted, dict):
                    raise AIProviderError(
                        "AI response is not a JSON object"
                    )

                return extracted

        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError
        ) as error:

            raise AIProviderError(
                "AI provider request failed"
            ) from error