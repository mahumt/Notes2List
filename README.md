# Notes2Cards: Telegram bot that turns highlighted notes into flashcards

Send a photo of your notes. The bot finds the words you highlighted, pairs each target-language word with its English meaning, lets you fix the list, and sends back a **CSV** or an **Anki-ready TXT** file.

Languages: Swedish (default), French, Arabic, Russian.

## How to mark your notes

| Mark | Meaning | Default |
| --- | --- | --- |
| Highlight colour 1 | Word in the target language | yellow |
| Highlight colour 2 | English meaning | green |
| Rectangle or circle drawn around a word + meaning | "These two belong together" | Optional |

- Draw a shape around each pair only when the notes are scattered. Notes in neat rows or columns pair up by reading order without shapes.
- You can mix the two on one page: shapes where it's messy, nothing where it's neat.
- Use your phone's photo markup (Photos → Edit → Markup on iPhone; Google Photos → Edit → Markup on Android) or a real highlighter.
- Change the colours with `/colours pink blue` (target first, then English).

In the preview, ▢ means the pair came from your shape, → means reading order, ↔ means nearness, and ⚠️ means check this one.

## Setup (tablet with Andronix Ubuntu, or any computer)

```bash
sudo apt update && sudo apt install -y python3 python3-pip python3-venv unzip
unzip notes2cards.zip && cd notes2cards
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env        # fill in the values (see below)
```

## Testing on Telegram, step by step

### 1. Create your bot (2 minutes)
1. In Telegram, open **@BotFather** (blue tick) and send `/newbot`.
2. Give it a name (e.g. *My Notes Cards*) and a username ending in `bot` (e.g. `mynotes_cards_bot`).
3. BotFather replies with a **token** like `123456:ABC-...`. Put it in `.env` as `TELEGRAM_BOT_TOKEN`. Keep it secret.
4. Optional: in BotFather, `/setcommands`, pick your bot, and paste:
   ```
   lang - choose the language of your notes
   colours - set highlight colours
   format - csv or txt
   tag - tag new cards (e.g. lesson3)
   export - download saved cards
   stats - how many cards per language
   fix - how to correct the list
   clear - delete saved cards for a language
   help - how it works
   ```

### 2. Lock the bot to you
Anyone who finds the bot could use your Gemini quota, so restrict it:
1. In `.env` set `ALLOWED_USER_IDS=0` and `MOCK_VISION=1`.
2. Run `python bot.py`, open your bot in Telegram and send `/start`.
3. It replies *"This is a private bot. Your Telegram user id is 123456789."* Put that number in `.env` as `ALLOWED_USER_IDS=123456789` and restart (Ctrl+C, then `python bot.py`).

### 3. Test without AI (mock mode)
With `MOCK_VISION=1` the bot returns three fake pairs for any photo, so you can test the whole flow for free:
1. `/start`: check the instructions appear.
2. Send any photo with the caption `fr`: you get three French pairs.
3. Reply `3: belle = beautiful (f)` and then `add chat = cat`: the list updates.
4. Tap **✅ Save**: you get `cards_fr_new_<date>.csv`.
5. `/format txt`, send another photo, Save: you get a TXT file.
6. `/export fr`, `/stats`, `/clear` (then pick French).

### 4. Test with real AI
1. Get a free Gemini key at **aistudio.google.com** → *Get API key*. Put it in `.env` as `GEMINI_API_KEY`.
2. Set `MOCK_VISION=0` and restart the bot.
3. Work through these test photos and note what goes wrong:

| # | Photo | What should happen |
| --- | --- | --- |
| 1 | Swedish notes in a neat two-column list, highlighted, no shapes | All pairs, marked → |
| 2 | Scattered notes with a shape around each pair | All pairs, marked ▢ |
| 3 | Mixed: some shapes, some neat rows | ▢ and → in one list |
| 4 | A word highlighted with no English | Listed with *(no translation)* ⚠️ |
| 5 | Same photo sent **as a file** (📎 → File) vs as a photo | File is usually read better |
| 6 | French with accents (é, è, ç) | Accents kept |
| 7 | Russian (with and without stress marks) | Cyrillic exact, stress marks only if written |
| 8 | Arabic handwriting, with caption `ar` | Arabic exact; expect more ⚠️ here |
| 9 | Wrong colours, e.g. pink and blue without running `/colours` first | Few or no pairs, so you know to set colours |
| 10 | Dim light or tilted photo | See where reading breaks |

4. Send each saved file to yourself and open it, and import a TXT into Anki (below).

### 5. Import into Anki
- **TXT (recommended):** Anki desktop → *File → Import* → pick the file. Deck, note type and tags are set by the file's header lines.
- **CSV:** *File → Import* → choose comma as separator, map *front* → Front, *back* → Back.
- AnkiDroid and AnkiMobile can import the same files.

## Everyday use
- Start the bot when you want to process notes: `source .venv/bin/activate && python bot.py`. Stop with Ctrl+C.
- Photos you send while the bot is off are processed when you start it again; Telegram keeps them for about 24 hours.
- Cards are saved in `data/cards.db`; `/export` always gives the full list for a language.

## Commands
`/lang sv|fr|ar|ru` · `/colours <target> <english>` · `/format csv|txt` · `/tag lesson3` (or `/tag off`) · `/export [lang] [csv|txt]` · `/stats` · `/clear` · `/fix` · `/help`

Fixing the list after a photo (reply as normal text):
- `3: hus = house` replaces pair 3
- `add hund = dog` adds a pair
- `del 3` or `del 2,4` deletes pairs
- `swap 3` swaps the two sides

## Files
- `bot.py`: Telegram handlers
- `notes2cards/vision.py`: the prompt and the Gemini call (plus mock)
- `notes2cards/edits.py`: fix commands
- `notes2cards/storage.py`: SQLite store
- `notes2cards/export.py`: CSV and Anki TXT
- `tests/`: run `python -m pytest -q`

## Notes
- Photos go to Google's Gemini API to be read. On the free tier Google may use the data to improve its models, so don't send anything private.
- If Google renames models, set `GEMINI_MODEL` in `.env` (default `gemini-flash-latest`).
