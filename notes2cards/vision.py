"""Photo -> highlighted word pairs, using Gemini's vision model (or a mock)."""
from __future__ import annotations

import asyncio
import logging
import re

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
4. A highlight with no partner is still a card. The learner noted it on purpose:
   - {target_colour} text with no English partner: write the English meaning yourself and set filled = "english".
   - {english_colour} text with no {lang_name} partner: write the {lang_name} word yourself and set filled = "target".
   - Never invent a partner when a real one is highlighted; filled stays null for normal pairs.

Writing a missing side (rule 4):
- Use the most common, natural meaning that fits the other words on the page.
- {fill_hint}
- If the word has several common meanings, give the most likely one and list up to two others in "note".

Reading rules:
- Copy highlighted text exactly as written, with all accents and letters ({char_hint}). Do not correct
  spelling or add words that are not highlighted (except a missing side under rule 4).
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


FILL_HINT = {
    "sv": "Swedish nouns you write get their article (en/ett); verbs in the infinitive with att only if the notes do that.",
    "fr": "French nouns you write get their article (le/la/l'/les) so the gender is clear; verbs in the infinitive.",
    "ar": "Arabic words you write get full short-vowel marks (harakat) so the learner can pronounce them.",
    "ru": "Russian words you write get stress marks (e.g. соба́ка); verbs in the infinitive.",
}


def build_prompt(lang: str, target_colour: str, english_colour: str) -> str:
    return PROMPT.format(
        fill_hint=FILL_HINT.get(lang, "Write it the way a dictionary would."),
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
    pairs[-1].confidence = 0.8
    pairs[-1].filled = "english"
    pairs[-1].note = "Mock: only the target word was highlighted; English written by the AI."
    return Extraction(language=lang, shapes_found=True, pairs=pairs, warnings=["Mock mode: these pairs are fake."])


NOT_FOR_PHOTOS = re.compile(r"tts|live|image|audio|embed|transcribe|translate|omni|learnlm|gemma|aqa")


def _version(name: str) -> tuple:
    m = re.search(r"gemini-(\d+)(?:\.(\d+))?", name)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


def _rank(name: str) -> tuple:
    """Prefer: stable over preview/experimental, full Flash over Flash-Lite, then newest version."""
    unstable = bool(re.search(r"preview|exp|latest", name))
    lite = "lite" in name
    return (not unstable, not lite, _version(name))


def choose_model(available: list[str], wanted: str, exclude: set[str] | None = None) -> str | None:
    """Use the wanted model if it exists; otherwise the best Flash model, skipping ones known to fail."""
    exclude = exclude or set()
    if wanted and wanted != "auto" and wanted in available and wanted not in exclude:
        return wanted
    flash = [
        n for n in available
        if n.startswith("gemini-") and "flash" in n and not NOT_FOR_PHOTOS.search(n) and n not in exclude
    ]
    return max(flash, key=_rank) if flash else None


class Vision:
    def __init__(self, settings: Settings):
        self.s = settings
        self._client = None
        self.model = settings.gemini_model
        self.failed: set[str] = set()  # models that answered 404 for this key
        if not settings.mock_vision:
            from google import genai  # imported lazily so mock mode needs no key

            self._client = genai.Client(api_key=settings.gemini_key)

    def available_models(self) -> list[str]:
        names = []
        for m in self._client.models.list():
            actions = getattr(m, "supported_actions", None) or []
            if actions and "generateContent" not in actions:
                continue
            names.append(m.name.removeprefix("models/"))
        return names

    def resolve_model(self) -> str:
        """Check the configured model exists; if not (or 'auto'), pick the newest Flash model."""
        if self.s.mock_vision:
            return "mock"
        names = self.available_models()
        chosen = choose_model(names, self.s.gemini_model, self.failed)
        if not chosen:
            raise RuntimeError("No usable Gemini Flash model found for this API key. Run: python list_models.py")
        if chosen != self.s.gemini_model and self.s.gemini_model != "auto":
            log.warning("Model %r not available; using %r instead.", self.s.gemini_model, chosen)
        self.model = chosen
        return chosen

    def _call(self, image: bytes, mime: str, prompt: str) -> Extraction:
        from google.genai import errors

        for _ in range(4):  # try up to 4 models before giving up
            try:
                return self._generate(image, mime, prompt)
            except errors.ClientError as e:
                if getattr(e, "code", None) != 404:
                    raise
                log.warning("Model %r refused (404): %s. Trying another model.", self.model, getattr(e, "message", e))
                self.failed.add(self.model)
                self.resolve_model()
        raise RuntimeError("No Gemini model accepted the request. Run: python list_models.py")

    def _generate(self, image: bytes, mime: str, prompt: str) -> Extraction:
        from google.genai import types

        resp = self._client.models.generate_content(
            model=self.model,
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
        if (p.target or p.english) and key not in seen:
            seen.add(key)
            pairs.append(p)
    ex.pairs = pairs
    return ex
