"""VoiceCast generation services: Gemini API when configured, clear demo mode otherwise."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PLATFORM_KEYS = ("linkedin", "x", "instagram", "blog")

def _demo_result(transcript, language, brand, instruction=""):
    idea = " ".join((transcript or "").split()).strip()
    short = idea[:230].rstrip(" .,;:") or "A useful idea worth sharing"
    audience = brand.target_audience or "people who can benefit from this idea"
    tone = brand.tone or "Warm and clear"
    hook = short[:110]
    return {
        "mode": "demo",
        "brief": {
            "key_points": [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", idea) if sentence.strip()][:5] or [short],
            "audience": audience,
            "problem": "The idea needs a clear explanation and practical next step.",
            "solution": short,
            "angle": "Explain the idea simply, then show why it matters.",
            "tone": tone,
            "cta": "What would you add to this idea?",
        },
        "drafts": {
            "linkedin": f"{hook}\n\nHere is the key thought: {short}\n\nWhy it matters: make the next step clear for {audience}.\n\nWhat would you add?",
            "x": f"1/ {hook}\n\n2/ The core idea: {short}\n\n3/ Keep the audience in mind: {audience}.\n\n4/ What would you add?",
            "instagram": f"0:00-0:03 | Hook: {hook}\n0:03-0:10 | Explain: {short}\n0:10-0:15 | On-screen text: One clear next step\n0:15-0:18 | CTA: What would you add?",
            "blog": f"# {hook}\n\n## The idea\n{short}\n\n## Who it helps\nThis idea is for {audience}.\n\n## A useful next step\nStart with one small action, learn from the result, and improve from there.\n\n## Conclusion\nA clear idea becomes more useful when people can act on it.",
        },
    }

def generate_content(transcript, language, brand, instruction=""):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "").strip()
    if not api_key or not model:
        return _demo_result(transcript, language, brand, instruction)
    prompt = f"""You are VoiceCast, a careful content assistant. Use the idea and brand profile below.
Write in {language}. Apply this edit instruction: {instruction or 'none'}.
Return only valid JSON with keys brief and drafts. brief must contain key_points (array), audience, problem, solution, angle, tone, cta. drafts must contain linkedin, x, instagram, blog, each as a string.
Write platform-native drafts. Do not invent facts, metrics, quotes, or sources. Mark uncertainty plainly.
Brand name: {brand.brand_name or 'not supplied'}
Audience: {brand.target_audience or 'not supplied'}
Focus: {brand.content_focus or 'not supplied'}
Tone: {brand.tone}
Use these phrases: {brand.phrases_to_use or 'none'}
Avoid these phrases: {brand.phrases_to_avoid or 'none'}
Emoji preference: {'yes' if brand.use_emoji else 'no'}
Hinglish level (0-100): {brand.hinglish_level}
Brand examples: {brand.sample_content[:3000] or 'none'}
Idea transcript: {transcript[:10000]}
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}).encode("utf-8")
    request = Request(url, data=payload, method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
    try:
        with urlopen(request, timeout=60) as response:
            raw = json.loads(response.read().decode("utf-8"))
        text = "".join(part.get("text", "") for part in raw["candidates"][0]["content"]["parts"])
        result = json.loads(text)
        if not isinstance(result, dict) or not isinstance(result.get("brief"), dict) or not isinstance(result.get("drafts"), dict):
            raise ValueError("The model response did not match the expected JSON structure.")
        for key in PLATFORM_KEYS:
            if not isinstance(result["drafts"].get(key), str):
                raise ValueError(f"Missing draft for {key}.")
        result["mode"] = "gemini"
        return result
    except (HTTPError, URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError, ValueError) as exc:
        result = _demo_result(transcript, language, brand, instruction)
        result["error"] = str(exc)
        return result
