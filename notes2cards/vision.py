"""Photo -> highlighted word pairs, using Gemini's vision model (or a mock)."""
from __future__ import annotations

import asyncio
import logging

from .config import LANGUAGES, Settings
from .models import Extraction, Pair

log = logging.getLogger(__name__)

PROMPT = """You read photos of a language learner's handwritten or printed notes.
The learner marked vocabulary like this:
- Text highlighted in {target_colour} is in the TARGET language ({lang_name}).
- Text highlighted in {english_colour} is the ENGLISH meaning.
- Optionally, a pen-drawn RECTANGLE, CIRCLE, ellipse or loop encloses one target highlight together with its
  English highlight. Each such shape is exactly one pair.

Your job: return every vocabulary pair.

Pairing rules, in order:
1. If shapes are drawn, every shape is one pair (grouping = "shape"). Use the {target_colour} text and the
   {english_colour} text inside that shape, even if they are far apart or on different lines.
2. Highlights not inside any shape: pair each {target_colour} highlight with the {english_colour} highlight
   that follows it in reading order or sits right next to it (grouping = "order" or "proximity").
   {lang_name} reading direction: {direction}. English reads left to right.
3. If a pairing is a guess, lower the confidence and say why in "note".
4. If a {target_colour} highlight has no English partner, still return it with english = "" and add a warning.
   An {english_colour} highlight with no partner: add a warning only.

Reading rules:
- Copy the text exactly as written, with all accents and letters ({char_hint}). Do not correct spelling,
  translate, or add words that are not highlighted.
- Keep articles or particles only if they are inside the highlight (e.g. Swedish "en"/"ett", French "le"/"la").
- Ignore text that is not highlighted, crossed-out text and page decorations.
- If a word is hard to read, give your best reading, confidence below 0.6, and a note.

The expected target language is {lang_name} ({lang_code}). If the notes are clearly in another of
Swedish/French/Arabic/Russian, set "language" to that code and add a warning.
"""

DIRECTION = {"ar": "right to left"}
CHAR_HINT = {
    "sv": "å, ä, ö",
    "fr": "é, è, ê, à, ç, œ and so on",
    "ar": "Arabic script, with short-vowel marks (harakat) only if written",
    "ru": "Cyrillic, with stress marks only if written",
}


def build_prompt(lang: str, target_colour: str, english_colour: str) -> str:
    return PROMPT.format(
        lang_name=LANGUAGES.get(lang, lang),
        lang_code=lang,
        target_colour=target_colour,
        english_colour=english_colour,
        direction=DIRECTION.get(lang, "left to right"),
        char_hint=CHAR_HINT.get(lang, "all letters"),
    )


MOCK = {
    "sv": [("en hund", "a dog"), ("springa", "to run"), ("vacker", "beautiful")],
    "fr": [("le chien", "the dog"), ("courir", "to run"), ("belle", "beautiful")],
    "ar": [("كَلْب", "dog"), ("يَرْكُض", "he runs"), ("جَمِيل", "beautiful")],
    "ru": [("соба́ка", "dog"), ("бе́гать", "to run"), ("краси́вый", "beautiful")],
}


def mock_extract(lang: str) -> Extraction:
    pairs = [Pair(target=t, english=e, grouping="shape", confidence=0.95) for t, e in MOCK.get(lang, MOCK["sv"])]
    pairs[-1].grouping = "order"
    pairs[-1].confidence = 0.7
    pairs[-1].note = "Mock: paired by reading order."
    return Extraction(language=lang, shapes_found=True, pairs=pairs, warnings=["Mock mode: these pairs are fake."])


class Vision:
    def __init__(self, settings: Settings):
        self.s = settings
        self._client = None
        if not settings.mock_vision:
            from google import genai  # imported lazily so mock mode needs no key

            self._client = genai.Client(api_key=settings.gemini_key)

    def _call(self, image: bytes, mime: str, prompt: str) -> Extraction:
        from google.genai import types

        resp = self._client.models.generate_content(
            model=self.s.gemini_model,
            contents=[types.Part.from_bytes(data=image, mime_type=mime), prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=Extraction,
                temperature=0,
            ),
        )
        if getattr(resp, "parsed", None) is not None:
            return resp.parsed
        return Extraction.model_validate_json(resp.text)

    async def extract(self, image: bytes, mime: str, lang: str, target_colour: str, english_colour: str) -> Extraction:
        if self.s.mock_vision:
            await asyncio.sleep(0.5)
            return mock_extract(lang)
        prompt = build_prompt(lang, target_colour, english_colour)
        result = await asyncio.to_thread(self._call, image, mime, prompt)
        return clean(result)


def clean(ex: Extraction) -> Extraction:
    """Trim whitespace and drop empty or duplicate pairs."""
    seen, pairs = set(), []
    for p in ex.pairs:
        p.target, p.english = p.target.strip(), p.english.strip()
        key = (p.target, p.english)
        if p.target and key not in seen:
            seen.add(key)
            pairs.append(p)
    ex.pairs = pairs
    return ex
