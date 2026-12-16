from pydantic import BaseModel


class GeminiClient:
    name = "gemini"

    def __init__(self, api_key: str, model: str, limiter=None):
        from google import genai

        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.limiter = limiter

    def generate(self, system: str, prompt: str, schema: type[BaseModel]) -> str:
        from google.genai import types

        if self.limiter:
            self.limiter.wait()
        resp = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.2,
            ),
        )
        return resp.text or ""
