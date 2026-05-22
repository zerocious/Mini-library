# Mini-library

Telegram bot for a shared book library with corporate email verification, SQLite storage, and QR-based borrowing.

Built with **aiogram 3**, **aiosqlite**, and **qrcode**.

## Features

- Corporate email verification (`@edu.misis.ru` only)
- Book catalog with holder status
- Take / return books by ID or QR scan
- Automatic QR sticker generation when a book is added
- Admin tools: delete books, reset ID counter, reprint QR codes
- Verification cooldown and 10-minute code expiry

## Project structure

```
Mini-library/
├── bot.py              # Bot handlers, FSM, entry point
├── database.py         # SQLite schema and queries
├── email_service.py    # SMTP verification emails
├── qr_service.py       # QR deep links and PNG generation
├── test_mail.py        # SMTP connectivity test
├── check_db.py         # Print database contents (debug)
├── requirements.txt
├── .env.example
└── library.db          # Created at runtime (ignored by git)
```

## Requirements

- Python 3.11+
- Telegram Bot Token from [@BotFather](https://t.me/BotFather)
- SMTP server for sending verification codes

## Setup

1. Clone the repository and create a virtual environment (do not commit it):

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux / macOS
pip install -r requirements.txt
```

2. Copy the example environment file and fill in your values:

```bash
copy .env.example .env         # Windows
# cp .env.example .env         # Linux / macOS
```

3. Run the bot:

```bash
python bot.py
```

On first start, the bot creates `library.db` and registers the admin from `ADMIN_ID`.

## Environment variables

| Variable | Description |
|----------|-------------|
| `BOT_TOKEN` | Telegram bot token |
| `ADMIN_ID` | Telegram numeric user ID of the admin |
| `SMTP_HOST` | SMTP server hostname |
| `SMTP_PORT` | SMTP port (587 for STARTTLS) |
| `SMTP_USER` | SMTP login |
| `SMTP_PASSWORD` | SMTP password |

## Commands

| Command | Who | Description |
|---------|-----|-------------|
| `/start` | All | Begin or repeat email verification |
| `/start book_<id>` | Verified | Take or return book via QR deep link |
| `/catalogue` | Verified | Show book catalog |
| `/take_book` | Verified | Take or return a book by numeric ID |
| `/add_book` | Verified | Add a new book (bot sends QR sticker) |
| `/delete_book` | Admin | Delete a free book |
| `/book_qr <id>` | Admin | Regenerate QR code for a book |
| `/reset_id` | Admin | Reset book ID counter (empty library only) |

## Keyboard buttons

| Button | Action |
|--------|--------|
| 📚 Каталог | Show catalog |
| 📖 Взять/Вернуть книгу | Manual take/return by ID |
| ➕ Добавить книгу | Add a new book |
| 🆘 Тех. поддержка | Contact admin |

## Authentication flow

1. User sends `/start`.
2. User enters a corporate `@edu.misis.ru` email.
3. Bot sends a 5-digit code via SMTP (10-minute TTL, resend cooldown).
4. User enters the code; email is stored on the user record.
5. Verified users can use catalog, borrowing, and add-book features.

Library commands are blocked until verification completes. Scanning a QR while unverified starts auth first; the book action runs automatically after a successful code entry.

## QR codes for borrowing

Each new book gets a QR image encoding a Telegram deep link:

```
https://t.me/<bot_username>?start=book_<id>
```

**Workflow:**

1. Add a book — the bot sends a QR image. Print it and attach to the physical book.
2. A verified user scans the QR with their phone camera.
3. Telegram opens the bot and toggles the book status:
   - **Free** → taken by the scanner
   - **Taken by scanner** → returned (free)
   - **Taken by someone else** → shows who holds it

Manual borrowing via **📖 Взять/Вернуть книгу** or `/take_book` works as a fallback.

Lost sticker? Admin can run `/book_qr <id>` to regenerate the QR.

## Test SMTP

```bash
python test_mail.py
```

Uses the same `SMTP_*` variables from `.env`.

## Inspect database

```bash
python check_db.py
```

Prints users, admins, books, and transaction history from `library.db`.

## Security

- Never commit `.env` — it contains secrets.
- If `.env` was ever shared publicly, rotate your bot token and SMTP credentials.
- `library.db` is local and ignored by git.
- Do not commit virtual environments (`venv/`, `myenv/`).
