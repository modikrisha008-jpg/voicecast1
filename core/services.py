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
    hook = short[:110]

    audience = (
        getattr(brand, "target_audience", "")
        or "people who can benefit from this idea"
    )
    tone = getattr(brand, "tone", "") or "Warm and clear"

    language_name = (language or "English").strip().lower()

    # Hinglish ko Hindi check se pehle check karte hain,
    # kyunki "hinglish" mein bhi "hindi" shabd ka hissa aata hai.
    if "hinglish" in language_name:
        brief = {
            "key_points": [
                sentence.strip()
                for sentence in re.split(r"(?<=[.!?])\s+", idea)
                if sentence.strip()
            ][:5] or [short],
            "audience": f"{audience} ke liye",
            "problem": "Idea ko clear explain karna aur practical next step dena zaroori hai.",
            "solution": f"Yeh idea: {short}",
            "angle": "Idea ko simple words mein explain karo aur batao ki yeh kyun matter karta hai.",
            "tone": "Warm aur clear",
            "cta": "Aap is idea mein kya add karoge?",
        }

        drafts = {
            "linkedin": (
                f"{hook}\n\n"
                f"Yeh hai main thought: {short}\n\n"
                f"{audience} ke liye iska next step clear rakhna useful ho sakta hai.\n\n"
                "Aap is idea mein kya add karoge?"
            ),
            "x": (
                f"1/ {hook}\n\n"
                f"2/ Core idea: {short}\n\n"
                f"3/ Audience ko dhyan mein rakhkar next step clear karo: {audience}.\n\n"
                "4/ Aap kya add karoge?"
            ),
            "instagram": (
                f"0:00-0:03 | Hook: {hook}\n"
                f"0:03-0:10 | Idea explain karo: {short}\n"
                "0:10-0:15 | On-screen text: Ek clear next step\n"
                "0:15-0:18 | CTA: Aap kya add karoge?"
            ),
            "blog": (
                f"# {hook}\n\n"
                f"## Idea kya hai?\n{short}\n\n"
                f"## Yeh kiske liye hai?\nYeh idea {audience} ke liye hai.\n\n"
                "## Ek useful next step\n"
                "Ek chhota action lo, result samjho, aur phir improve karo.\n\n"
                "## Conclusion\n"
                "Clear idea tab zyada useful banta hai jab log us par action le saken."
            ),
        }

    elif "hindi" in language_name or "हिंदी" in language_name:
        brief = {
            "key_points": [
                sentence.strip()
                for sentence in re.split(r"(?<=[.!?])\s+", idea)
                if sentence.strip()
            ][:5] or [short],
            "audience": f"{audience} के लिए",
            "problem": "विचार को साफ़ तरीके से समझाना और अगला व्यावहारिक कदम बताना ज़रूरी है।",
            "solution": f"यह विचार: {short}",
            "angle": "विचार को सरल शब्दों में समझाएँ और बताएँ कि यह क्यों उपयोगी है।",
            "tone": "सरल और स्पष्ट",
            "cta": "आप इस विचार में क्या जोड़ेंगे?",
        }

        drafts = {
            "linkedin": (
                f"{hook}\n\n"
                f"मुख्य विचार यह है: {short}\n\n"
                f"{audience} के लिए अगला कदम स्पष्ट रखना उपयोगी हो सकता है।\n\n"
                "आप इस विचार में क्या जोड़ेंगे?"
            ),
            "x": (
                f"1/ {hook}\n\n"
                f"2/ मुख्य विचार: {short}\n\n"
                f"3/ दर्शकों को ध्यान में रखकर अगला कदम स्पष्ट करें: {audience}.\n\n"
                "4/ आप क्या जोड़ेंगे?"
            ),
            "instagram": (
                f"0:00-0:03 | शुरुआत: {hook}\n"
                f"0:03-0:10 | विचार समझाएँ: {short}\n"
                "0:10-0:15 | स्क्रीन टेक्स्ट: एक स्पष्ट अगला कदम\n"
                "0:15-0:18 | सवाल: आप क्या जोड़ेंगे?"
            ),
            "blog": (
                f"# {hook}\n\n"
                f"## विचार क्या है?\n{short}\n\n"
                f"## यह किसके लिए है?\nयह विचार {audience} के लिए है।\n\n"
                "## एक उपयोगी अगला कदम\n"
                "एक छोटा कदम उठाएँ, परिणाम समझें और फिर सुधार करें।\n\n"
                "## निष्कर्ष\n"
                "स्पष्ट विचार तब अधिक उपयोगी बनता है जब लोग उस पर काम कर सकें।"
            ),
        }

    else:
        brief = {
            "key_points": [
                sentence.strip()
                for sentence in re.split(r"(?<=[.!?])\s+", idea)
                if sentence.strip()
            ][:5] or [short],
            "audience": audience,
            "problem": "The idea needs a clear explanation and practical next step.",
            "solution": short,
            "angle": "Explain the idea simply, then show why it matters.",
            "tone": tone,
            "cta": "What would you add to this idea?",
        }

        drafts = {
            "linkedin": (
                f"{hook}\n\n"
                f"Here is the key thought: {short}\n\n"
                f"Why it matters: make the next step clear for {audience}.\n\n"
                "What would you add?"
            ),
            "x": (
                f"1/ {hook}\n\n"
                f"2/ The core idea: {short}\n\n"
                f"3/ Keep the audience in mind: {audience}.\n\n"
                "4/ What would you add?"
            ),
            "instagram": (
                f"0:00-0:03 | Hook: {hook}\n"
                f"0:03-0:10 | Explain: {short}\n"
                "0:10-0:15 | On-screen text: One clear next step\n"
                "0:15-0:18 | CTA: What would you add?"
            ),
            "blog": (
                f"# {hook}\n\n"
                f"## The idea\n{short}\n\n"
                f"## Who it helps\nThis idea is for {audience}.\n\n"
                "## A useful next step\n"
                "Start with one small action, learn from the result, "
                "and improve from there.\n\n"
                "## Conclusion\n"
                "A clear idea becomes more useful when people can act on it."
            ),
        }

    return {
        "mode": "demo",
        "brief": brief,
        "drafts": drafts,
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

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )

    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    request = Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )

    try:
        with urlopen(request, timeout=60) as response:
            raw = json.loads(response.read().decode("utf-8"))

        text = "".join(
            part.get("text", "")
            for part in raw["candidates"][0]["content"]["parts"]
        )
        result = json.loads(text)

        if (
            not isinstance(result, dict)
            or not isinstance(result.get("brief"), dict)
            or not isinstance(result.get("drafts"), dict)
        ):
            raise ValueError(
                "The model response did not match the expected JSON structure."
            )

        for key in PLATFORM_KEYS:
            if not isinstance(result["drafts"].get(key), str):
                raise ValueError(f"Missing draft for {key}.")

        result["mode"] = "gemini"
        return result

    except (
        HTTPError,
        URLError,
        TimeoutError,
        KeyError,
        IndexError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        result = _demo_result(transcript, language, brand, instruction)
        result["error"] = str(exc)
        return result