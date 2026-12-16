"""Print the Gemini models your API key can use, and which one the bot would pick.

Run:  python list_models.py
"""
from notes2cards.config import Settings
from notes2cards.vision import Vision, choose_model

s = Settings()
if not s.gemini_key:
    raise SystemExit("GEMINI_API_KEY is empty in .env")
s.mock_vision = False
names = sorted(Vision(s).available_models())
print("Models that can read photos (generateContent):")
for n in names:
    print("  ", n)
print("\nGEMINI_MODEL in .env:", s.gemini_model)
print("The bot will use:     ", choose_model(names, s.gemini_model))
