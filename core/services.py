"""VoiceCast generation services: Gemini API when configured, clear demo mode otherwise."""

import json
import logging
import os
import re
import time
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


logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.6-flash"
DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"


class GeminiError(Exception):
    """Gemini could not produce a result. The message is safe to show to the user."""


def ai_configured():
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def demo_brief(transcript, language, brand):
    brief = _demo_result(transcript, language, brand)["brief"]
    points = brief.get("key_points") or [""]
    brief.setdefault("hook", points[0][:150])
    brief.setdefault("story", " ".join((transcript or "").split())[:600])
    brief.setdefault("takeaway", brief.get("solution", ""))
    brief.setdefault("sensitive", False)
    return brief


def demo_drafts(transcript, language, brand):
    return _demo_result(transcript, language, brand)["drafts"]


# --- Gemini calls -----------------------------------------------------------

def _models():
    primary = os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL
    fallback = os.environ.get("GEMINI_FALLBACK_MODEL", "").strip() or DEFAULT_FALLBACK_MODEL
    return [primary] if fallback == primary else [primary, fallback]


def _request(model, prompt, schema, temperature):
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "temperature": temperature,
        },
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": os.environ["GEMINI_API_KEY"].strip(),
        },
    )
    with urlopen(request, timeout=90) as response:
        raw = json.loads(response.read().decode("utf-8"))
    parts = raw["candidates"][0]["content"]["parts"]
    return json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))


_quota_hit = {}  # model -> time of its last quota error; skipped for a while after one


def _call_gemini(prompt, schema, temperature):
    """Try the main model, then the fallback. Busy or broken replies get one retry."""
    last = "error"
    models = _models()
    # A model that just ran out of quota is skipped for 10 minutes, unless it is the only one left.
    ready = [m for m in models if time.time() - _quota_hit.get(m, 0) > 600] or models[-1:]

    for model in ready:
        for attempt in range(2):
            try:
                return _request(model, prompt, schema, temperature)
            except HTTPError as exc:
                body = " ".join(exc.read().decode("utf-8", "ignore").split())[:200]
                logger.warning("Gemini %s HTTP %s: %s", model, exc.code, body)
                if exc.code == 429:
                    _quota_hit[model] = time.time()
                    last = "quota"
                    break  # quota is per model: go to the fallback
                if exc.code in (500, 502, 503, 504):
                    last = "busy"
                    time.sleep(1.5)
                    continue
                if exc.code == 404:
                    last = "model"
                    break
                raise GeminiError("Gemini rejected the request. Check GEMINI_API_KEY and GEMINI_MODEL in .env.") from exc
            except (URLError, TimeoutError) as exc:
                logger.warning("Gemini %s network error: %s", model, exc)
                last = "network"
                continue
            except (KeyError, IndexError, ValueError) as exc:
                logger.warning("Gemini %s unreadable reply: %s", model, exc)
                last = "unreadable"
                continue

    messages = {
        "quota": "Gemini's free quota is used up for today. Try again later, or use an API key with billing enabled.",
        "busy": "Gemini is busy right now. Wait a minute and try again.",
        "network": "Couldn't reach Gemini. Check your internet connection and try again.",
        "model": "The Gemini model in .env isn't available. Check GEMINI_MODEL.",
    }
    raise GeminiError(messages.get(last, "Gemini sent a reply we couldn't read. Try again."))


# --- Prompt pieces ----------------------------------------------------------

def _language_rule(language, brand):
    language = (language or "English").strip().lower()
    if "hinglish" in language:
        level = getattr(brand, "hinglish_level", 35)
        return (
            "Hinglish: the natural Roman-script mix of Hindi and English that Indian creators use online "
            f"(for example \"Seedhi baat, consistency hi key hai\"). Hindi share about {level}/100. "
            "Never use Devanagari script."
        )
    if "hindi" in language:
        return "Hindi in Devanagari script. Common English tech words may stay in English."
    return "English only. Do not use Hindi or Hinglish words, even if the transcript or brand examples do."


def _brand_context(brand):
    lines = [
        f"Brand or creator: {brand.brand_name or 'not given'}",
        f"Audience: {brand.target_audience or 'not given'}",
        f"Content focus: {brand.content_focus or 'not given'}",
        f"Tone: {brand.tone or 'warm and clear'}",
        f"Signature phrases (optional, use at most 2 per draft and only where natural): {brand.phrases_to_use or 'none'}",
        f"Never use these phrases: {brand.phrases_to_avoid or 'none'}",
        "Emoji: " + ("at most 2 per draft, only where they add something" if brand.use_emoji else "none at all"),
    ]
    if brand.sample_content.strip():
        lines.append(
            "Examples of the creator's past writing. Match their rhythm and vocabulary; never copy them:\n"
            + brand.sample_content.strip()[:2500]
        )
    return "\n".join(lines)


BRIEF_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "hook": {"type": "STRING"},
        "story": {"type": "STRING"},
        "key_points": {"type": "ARRAY", "items": {"type": "STRING"}},
        "takeaway": {"type": "STRING"},
        "audience": {"type": "STRING"},
        "problem": {"type": "STRING"},
        "solution": {"type": "STRING"},
        "angle": {"type": "STRING"},
        "cta": {"type": "STRING"},
        "tone": {"type": "STRING"},
        "sensitive": {"type": "BOOLEAN"},
    },
    "required": ["hook", "story", "key_points", "takeaway", "audience", "problem",
                 "solution", "angle", "cta", "tone", "sensitive"],
}

PLATFORM_SCHEMAS = {
    "linkedin": {"type": "STRING"},
    "x": {"type": "ARRAY", "items": {"type": "STRING"}},
    "instagram": {
        "type": "OBJECT",
        "properties": {
            "beats": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "time": {"type": "STRING"},
                        "voiceover": {"type": "STRING"},
                        "on_screen": {"type": "STRING"},
                    },
                    "required": ["time", "voiceover", "on_screen"],
                },
            },
            "caption": {"type": "STRING"},
        },
        "required": ["beats", "caption"],
    },
    "blog": {
        "type": "OBJECT",
        "properties": {
            "title": {"type": "STRING"},
            "meta_description": {"type": "STRING"},
            "body": {"type": "STRING"},
        },
        "required": ["title", "meta_description", "body"],
    },
}

PLATFORM_RULES = {
    "linkedin": (
        "linkedin: a LinkedIn post of 1,000 to 1,800 characters. Line 1 is the hook, under 12 words, on its own line. "
        "Then short paragraphs of 1 to 2 sentences separated by blank lines: the story, what I learned, the takeaway. "
        "End with one question that invites comments, then up to 3 relevant hashtags on the last line. "
        "Professional but personal; plain text, no markdown."
    ),
    "x": (
        "x: an X thread as a list of 5 to 7 posts. Post 1 is the hook and must make sense on its own. "
        "One idea per post, each under 260 characters. Do not number the posts (the app adds numbers). "
        "The last post gives the takeaway and the call to action. Plain text, no markdown."
    ),
    "instagram": (
        "instagram: a 30 to 45 second Reel script as 5 to 7 beats. Each beat has time (like 0:00-0:03), "
        "voiceover (what the creator says out loud: spoken style, short sentences) and on_screen "
        "(at most 6 words of on-screen text). Beat 1 is 0:00-0:03 and is a pattern-interrupt hook that makes people stop "
        "scrolling. The last beat is the call to action. caption: 1 to 2 lines plus up to 5 hashtags."
    ),
    "blog": (
        "blog: title is an SEO title under 60 characters that includes the main keyword. meta_description is under "
        "155 characters. body is 600 to 900 words of Markdown: an intro that opens with the story, 3 to 4 sections with "
        "## headings, and a conclusion with the takeaway and call to action. No # heading inside body."
    ),
}

DRAFT_RULES = """Rules for every draft:
- Write as the creator, in the first person, from the brief. Never paste sentences from the transcript.
- The first words must earn attention. Never open with filler such as "So", "Basically", "So basically", "Okay so", "Hey guys" or "In today's world".
- Sound like a real person: concrete details from the story, short sentences, no corporate buzzwords.
- Each platform gets its own native draft, not the same text reformatted.
- Do not invent facts, numbers, names, studies or quotes, and do not add scientific or medical explanations the creator didn't give.
- If the topic is personal (health, money, relationships), share it as personal experience and do not give medical or financial advice."""


def _brief_prompt(transcript, language, brand):
    return f"""You are an editor preparing a creator's spoken brain-dump for social media.
The transcript below was dictated and run through speech-to-text, so it rambles and repeats, has filler words, and has mis-heard words.

Turn it into a clean content brief:
- Work out what the speaker means. Fix mis-heard words from context (for example "I will suffering" means "I've been dealing with"), and spell technical or medical terms correctly.
- Drop filler and false starts ("so basically", "umm", "like", "you know", "okay so") and repetition.
- Keep the speaker's real facts, story and opinions. Do not invent numbers, names, quotes or events.

Fields:
- hook: one scroll-stopping opening line for the audience, at most 15 words.
- story: the speaker's story in 3 to 5 clean first-person sentences.
- key_points: 3 to 5 points, one short sentence each.
- takeaway: the single insight the audience should remember, one sentence.
- audience: who this is for, specifically.
- problem, solution, angle: one sentence each.
- cta: one natural call to action.
- tone: 3 to 5 words.
- sensitive: true if the topic involves health, money, relationships or other personal matters.

Language for every field: {_language_rule(language, brand)}

Creator profile:
{_brand_context(brand)}

TRANSCRIPT:
<<<
{transcript[:12000]}
>>>"""


def _drafts_prompt(brief, language, brand, platforms, instruction, current, feedback):
    clean_brief = {k: v for k, v in brief.items() if k in BRIEF_SCHEMA["properties"]}
    parts = []
    if instruction:
        parts.append(
            f"MAIN TASK: the creator asked for this change: \"{instruction}\". It overrides the length and format "
            "targets below. Make the change clearly visible: \"shorter\" means cut at least a third, \"punchier\" means "
            "shorter sentences and a stronger hook."
        )
    parts += [
        "You write social media drafts for a creator, from a reviewed content brief.",
        f"Language for every draft: {_language_rule(language, brand)}",
        "Creator profile:\n" + _brand_context(brand),
        "Content brief (the source of truth):\n" + json.dumps(clean_brief, ensure_ascii=False, indent=1),
        "Write these drafts:\n" + "\n".join(f"- {PLATFORM_RULES[p]}" for p in platforms),
        DRAFT_RULES,
    ]
    if instruction:
        parts.append(
            "Apply the requested change to these current drafts and keep everything else that already works:\n" + json.dumps({p: current.get(p, "") for p in platforms}, ensure_ascii=False, indent=1)
        )
    if feedback:
        parts.append(
            "Your previous attempt broke these rules. Fix every one:\n" + "\n".join(f"- {item}" for item in feedback)
        )
    return "\n\n".join(parts)


# --- Formatting and checks --------------------------------------------------

FILLER_OPENING = re.compile(
    r"^\W*(so basically|basically|so\b|umm*|uh+|okay so|ok so|hey guys|in today'?s (fast[- ]paced )?world)", re.I
)


SHORTER = re.compile(r"short|concise|trim|cut|brief|chhota|chota|kam karo", re.I)


def _format(platform, value):
    if platform == "linkedin":
        return value.strip()
    if platform == "x":
        posts = [post.strip() for post in value if post.strip()]
        return "\n\n".join(f"{i}/{len(posts)} {post}" for i, post in enumerate(posts, 1))
    if platform == "instagram":
        beats = [
            f"[{beat['time'].strip()}]\nVO: {beat['voiceover'].strip()}\nON-SCREEN: {beat['on_screen'].strip()}"
            for beat in value["beats"]
        ]
        return "\n\n".join(beats) + f"\n\nCAPTION: {value['caption'].strip()}"
    return (
        f"Title: {value['title'].strip()}\n"
        f"Meta description: {value['meta_description'].strip()}\n\n"
        f"{value['body'].strip()}"
    )


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _copied_phrase(text, transcript, size=10):
    """A run of `size` words that appears in both the draft and the transcript, if any."""
    spoken = _words(transcript)
    shingles = {" ".join(spoken[i:i + size]) for i in range(len(spoken) - size + 1)}
    written = _words(text)
    for i in range(len(written) - size + 1):
        chunk = " ".join(written[i:i + size])
        if chunk in shingles:
            return chunk
    return ""


def _problems(platform, value, brand, transcript, revising=False):
    """Rule checks for one platform's draft. Returns readable problems for a retry.
    When revising, the creator's instruction decides length, so length checks are skipped."""
    problems = []
    name = {"linkedin": "LinkedIn", "x": "X thread", "instagram": "Reel", "blog": "Blog"}[platform]

    if platform == "linkedin":
        opening, text = value, value
    elif platform == "x":
        opening, text = (value[0] if value else ""), "\n".join(value)
    elif platform == "instagram":
        beats = value.get("beats", [])
        opening = beats[0]["voiceover"] if beats else ""
        text = "\n".join(beat["voiceover"] for beat in beats)
    else:
        opening, text = value.get("body", ""), value.get("body", "")

    if FILLER_OPENING.match(opening):
        problems.append(f"{name}: it opens with filler (\"{opening[:30]}\"). Open with the hook.")
    if "so basically" in text.lower():
        problems.append(f"{name}: remove \"so basically\".")
    copied = _copied_phrase(text, transcript)
    if copied:
        problems.append(f"{name}: it copies the transcript word for word (\"{copied}\"). Rewrite it in clean words.")
    for phrase in [p.strip() for p in (brand.phrases_to_avoid or "").split(",") if p.strip()]:
        if phrase.lower() in text.lower():
            problems.append(f"{name}: it uses the banned phrase \"{phrase}\".")
    used = [p.strip() for p in (brand.phrases_to_use or "").split(",") if p.strip() and p.strip().lower() in text.lower()]
    if len(used) > 2:
        problems.append(f"{name}: it uses {len(used)} signature phrases ({', '.join(used)}). Use at most 2.")

    if platform == "linkedin":
        if not revising and not 700 <= len(value) <= 3000:
            problems.append(f"LinkedIn: it is {len(value)} characters. Aim for 1,000 to 1,800.")
        if "**" in value or re.search(r"^#+ ", value, re.M):
            problems.append("LinkedIn: remove markdown (** or # headings).")
    elif platform == "x":
        if not revising and not 4 <= len(value) <= 8:
            problems.append(f"X thread: it has {len(value)} posts. Write 5 to 7.")
        long_posts = [i + 1 for i, post in enumerate(value) if len(post) > 270]
        if long_posts:
            problems.append(f"X thread: posts {long_posts} are over 270 characters. Shorten them.")
    elif platform == "instagram":
        if not revising and not 4 <= len(beats) <= 8:
            problems.append(f"Reel: it has {len(beats)} beats. Write 5 to 7.")
        if beats and not beats[0]["time"].strip().startswith("0:00"):
            problems.append("Reel: beat 1 must start at 0:00.")
    else:
        body = value.get("body", "")
        if len(re.findall(r"^## ", body, re.M)) < 2:
            problems.append("Blog: use 3 to 4 sections with ## headings.")
        if not revising and len(body.split()) < 450:
            problems.append(f"Blog: the body is {len(body.split())} words. Write 600 to 900.")
    return problems


# --- Public API ---------------------------------------------------------------

def generate_brief(transcript, language, brand):
    """Clean a spoken transcript into a structured brief. Raises GeminiError."""
    brief = _call_gemini(_brief_prompt(transcript, language, brand), BRIEF_SCHEMA, temperature=0.4)
    if not isinstance(brief, dict) or not brief.get("hook"):
        raise GeminiError("Gemini sent an incomplete brief. Try again.")
    return brief


def generate_drafts(brief, language, brand, platforms=PLATFORM_KEYS, transcript="", instruction="", current=None):
    """Write drafts for `platforms` from the brief, check them, and retry once for any that break the rules.
    Returns {platform: text}. Raises GeminiError."""
    platforms = [p for p in PLATFORM_KEYS if p in platforms]
    current = current or {}

    def ask(targets, feedback=None):
        schema = {
            "type": "OBJECT",
            "properties": {p: PLATFORM_SCHEMAS[p] for p in targets},
            "required": list(targets),
        }
        prompt = _drafts_prompt(brief, language, brand, targets, instruction, current, feedback)
        result = _call_gemini(prompt, schema, temperature=0.8)
        if not isinstance(result, dict) or any(p not in result for p in targets):
            raise GeminiError("Gemini sent incomplete drafts. Try again.")
        return result

    result = ask(platforms)
    revising = bool(instruction)
    issues = {p: _problems(p, result[p], brand, transcript, revising) for p in platforms}
    if instruction and SHORTER.search(instruction):
        for p in platforms:
            before, after = len(current.get(p, "")), len(_format(p, result[p]))
            if before and after > before * 0.8:
                issues[p].append(
                    f"{p}: you were asked to make it shorter, but it went from {before} to {after} characters. "
                    f"Cut it to under {int(before * 0.7)} characters."
                )
    failing = [p for p in platforms if issues[p]]

    if failing:
        logger.info("Draft checks failed, retrying %s: %s", failing, issues)
        try:
            retry = ask(failing, [item for p in failing for item in issues[p]])
            for p in failing:
                if len(_problems(p, retry[p], brand, transcript, revising)) <= len(issues[p]):
                    result[p] = retry[p]
        except GeminiError:
            pass  # keep the first attempt rather than fail the whole request

    return {p: _format(p, result[p]) for p in platforms}


PLATFORM_WORDS = {
    "linkedin": ("linkedin",),
    "x": ("x thread", "thread", "tweet", "twitter", " x "),
    "instagram": ("reel", "instagram", "insta", "script"),
    "blog": ("blog", "article"),
}


def platforms_in(instruction):
    """Platforms an edit instruction names, e.g. 'make the LinkedIn post shorter' -> ('linkedin',)."""
    text = f" {instruction.lower()} "
    return tuple(p for p in PLATFORM_KEYS if any(word in text for word in PLATFORM_WORDS[p]))
