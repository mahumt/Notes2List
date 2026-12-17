# Notes2Cards: Telegram bot that turns highlighted notes into flashcards

Send a photo of your notes. The bot finds the words you highlighted, pairs each target-language word with its English meaning (and writes the missing side if you highlighted only one, marked 🤖), lets you fix the list, and adds the cards to file per language makred 'TargetLanguage_cards.csv`. i.e. the file gets updated each time instead of creating a new file with only current words.
An Anki-ready `Swedish_cards.txt`. After each save you get the full, updated file back.

Languages: Swedish (default), French, Arabic, Russian.

## Where things run

The code runs on your laptop or android; Telegram is only used to carry the messages. This means that the bot needs to be started before Telegram can do the notes to list conversion. For a always-on solution cloud server is needed.
a. If android is being used. Download Andronix and use Vscode in it.

| 🖥️ Terminal | 📱 Telegram, in your bot's chat |
| --- | --- |
| Setup and `python bot.py` (keep it running) | `/start`, `/lang fr`, `/export` … and your photos |
| Ctrl+C stops the bot | Works only while `python bot.py` is running |

For a slower, click-by-click version of everything below, see the setup guide doc.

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

In the preview, ▢ means the pair came from your shape, → means reading order, ↔ means nearness, 🤖 means the AI wrote that side because you highlighted only the other one, and ⚠️ means check this one.

## Your growing files

- One file per language lives on the tablet in `data/exports/`, e.g. `Swedish_cards.csv` and `Swedish_cards.txt`.
- Each save **adds** the new cards to the end. Existing lines are never rewritten, and duplicates are skipped.
- `/export sv` sends the current file at any time.
- `/clear` (or `/delete`), then pick a language, gives two choices: **Keep a backup** renames the file (e.g. `Swedish_cards_cleared_2026-12-16.csv`) and starts a fresh one; **Delete for good** removes the cards, the file and old backups for that language.
- Telegram can't edit a file already on your phone, so each save sends a new copy with the same name. Use the newest one.

## Setup (with Andronix Ubuntu, or any computer)

In 🖥️ the terminal (in Andronix you're usually root, so no `sudo`; add it if you get "Permission denied"):

```bash
apt update && apt install -y python3 python3-pip python3-venv unzip nano
cp /sdcard/Download/notes2cards.zip ~/ && cd ~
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
   clear - start over: keep a backup or delete for good
   help - how it works
   ```

### 2. Lock the bot to you
Anyone who finds the bot could use your Gemini quota, so restrict it:
1. In `.env` set `ALLOWED_USER_IDS=0` and `MOCK_VISION=1`.
2. In 🖥️ the terminal run `python bot.py`. In 📱 Telegram open **your bot** (not BotFather) and send `/start`.
3. It replies *"This is a private bot. Your Telegram user id is 123456789."* Put that number in `.env` as `ALLOWED_USER_IDS=123456789` and restart (Ctrl+C, then `python bot.py`).

### 3. Test without AI (mock mode)
With `MOCK_VISION=1` the bot returns three fake pairs for any photo, so you can test the whole flow for free:
1. `/start`: check the instructions appear.
2. Send any photo with the caption `fr`: you get three French pairs. Pair 3 is marked 🤖, as if the AI wrote its English side.
3. Reply `3: belle = beautiful (f)` and then `add chat = cat`: the list updates.
4. Tap **✅ Save**: you get `French_cards.csv` with all French cards so far, captioned "… in total · … new".
5. `/format txt`, send another photo, Save: you get `French_cards.txt`. It says the cards were already saved, because duplicates are skipped.
6. `/export fr`, `/stats`, `/clear` (pick French, then Keep a backup or Delete for good).

### 4. Test with real AI
1. Get a free Gemini key at **aistudio.google.com** → *Get API key*. Put it in `.env` as `GEMINI_API_KEY`.
2. Set `MOCK_VISION=0`, leave `GEMINI_MODEL=auto`, and restart the bot. The terminal prints `Using Gemini model: …`. To see every model your key can use: `python list_models.py`.
3. Work through these test photos and note what goes wrong:

| # | Photo | What should happen |
| --- | --- | --- |
| 1 | Swedish notes in a neat two-column list, highlighted, no shapes | All pairs, marked → |
| 2 | Scattered notes with a shape around each pair | All pairs, marked ▢ |
| 3 | Mixed: some shapes, some neat rows | ▢ and → in one list |
| 4a | A target word highlighted with no English | English written by the AI, marked 🤖 |
| 4b | An English word highlighted with no target word | Target word written by the AI, marked 🤖 (Swedish with en/ett, French with le/la) |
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
- Cards are saved in `data/cards.db` and in the growing files in `data/exports/`.
- Re-importing the newest file into Anki is safe: Anki recognises cards it already has (same front) and skips or updates them.

## Updating to a new version

Your settings (`.env`) and cards (`data/`) aren't in the zip, so keep them when you unzip a new version:

```bash
cd ~
cp notes2cards/.env ~/env-backup
cp -r notes2cards/data ~/data-backup 2>/dev/null
cp /sdcard/Download/notes2cards.zip ~/
unzip -o notes2cards.zip
cp ~/env-backup notes2cards/.env
cd notes2cards && source .venv/bin/activate && pip install -r requirements.txt
python bot.py
```

`unzip -o` replaces the code files but leaves `.env`, `.venv` and `data/` in place; the backups are just in case.

## Commands
`/lang sv|fr|ar|ru` · `/colours <target> <english>` · `/format csv|txt` · `/tag lesson3` (or `/tag off`) · `/export [lang] [csv|txt]` · `/stats` · `/clear` (or `/delete`) · `/fix` · `/help`

Fixing the list after a photo (reply as normal text):
- `3: hus = house` replaces pair 3
- `add hund = dog` adds a pair
- `del 3` or `del 2,4` deletes pairs
- `swap 3` swaps the two sides

## Files
- `bot.py`: Telegram handlers
- `list_models.py`: lists the Gemini models your key can use
- `notes2cards/config.py`: reads `.env`
- `notes2cards/models.py`: the shape of a word pair
- `notes2cards/vision.py`: the prompt, model choice and the Gemini call (plus mock)
- `notes2cards/edits.py`: fix commands
- `notes2cards/storage.py`: SQLite store
- `notes2cards/export.py`: the growing CSV and Anki TXT files, backups and deletion
- `tests/`: run `python -m pytest -q`

## Notes
- Photos go to Google's Gemini API to be read. On the free tier Google may use the data to improve its models, so don't send anything private.
- `GEMINI_MODEL=auto` (the default) picks the newest Gemini Flash model your key can use. To force one, put its name there; `python list_models.py` lists them.
