# Gemini API integration (structured output)
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError
from app.schemas import GeneratePostRequest, GeneratedPostResponse

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

FALLBACK_MODELS = [
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

PLATFORM_RULES = {
    "x": "Max 280 characters total. Punchy, concise, max 2 hashtags.",
    "linkedin": "150-300 words. Short paragraphs, scannable, 3-5 hashtags.",
    "instagram": "Engaging visual-first caption, line breaks, 5-8 hashtags.",
}


def generate_social_post(req: GeneratePostRequest) -> GeneratedPostResponse:
    rules = PLATFORM_RULES[req.platform]
    hashtag_instruction = (
        "Include relevant hashtags."
        if req.include_hashtags
        else "Return an empty hashtags list."
    )

    prompt = (
        f"Write a {req.tone} {req.platform} post about: {req.topic}\n"
        f"Target audience: {req.target_audience}\n"
        f"Platform rules: {rules}\n"
        f"{hashtag_instruction}"
    )

    config = types.GenerateContentConfig(
        system_instruction="You are an expert social media strategist. Output strictly valid JSON matching the schema.",
        response_mime_type="application/json",
        response_schema=GeneratedPostResponse,
        temperature=0.7,
    )

    last_error = None
    for model_name in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return GeneratedPostResponse.model_validate_json(response.text)
        except APIError as e:
            last_error = e
            if e.code in (404, 429, 503):
                print(f"[AI_ENGINE] {model_name} failed ({e.code}), trying next model...")
                time.sleep(1)
                continue
            raise

    raise last_error