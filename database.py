import aiosqlite
from datetime import datetime, timedelta, timezone

VERIFICATION_TTL_MINUTES = 10

# --- СХЕМА БАЗЫ ДАННЫХ ---
DB_SCHEMA = {
    'users': '''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_tg_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            full_name TEXT,
            email TEXT
        )
    ''',

    'admins': '''
        CREATE TABLE IF NOT EXISTS admins (
            admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_tg_id INTEGER UNIQUE NOT NULL,
            FOREIGN KEY(user_tg_id) REFERENCES users(user_tg_id)
        )
    ''',

    'givers': '''
        CREATE TABLE IF NOT EXISTS givers (
            giver_id INTEGER PRIMARY KEY AUTOINCREMENT,
            giver_name TEXT NOT NULL,
            giver_surname TEXT NOT NULL
        )
    ''',

    'email_verifications': '''
        CREATE TABLE IF NOT EXISTS email_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_tg_id INTEGER NOT NULL UNIQUE,
            email TEXT NOT NULL,
            code TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''',

    'books': '''
        CREATE TABLE IF NOT EXISTS books (
            book_id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_name TEXT NOT NULL,
            book_author TEXT,
            book_genre TEXT,
            book_difficulty TEXT,
            giver_id INTEGER,
            user_id INTEGER,
            status TEXT DEFAULT 'free',

            FOREIGN KEY(giver_id) REFERENCES givers(giver_id),
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
    ''',

    'book_transactions': '''
        CREATE TABLE IF NOT EXISTS book_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            action_type TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY(book_id) REFERENCES books(book_id),
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
    '''
}


class Database:
    def __init__(self, db_name: str):
        self.db_name = db_name

    async def create_tables(self):
        async with aiosqlite.connect(self.db_name) as db:
            for query in DB_SCHEMA.values():
                await db.execute(query)
            await self._migrate(db)
            await db.commit()
        print("Таблицы проверены/созданы", end="\n")

    async def _migrate(self, db):
        cursor = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cursor.fetchall()]
        if 'email' not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN email TEXT")

        await db.execute("""
            UPDATE books SET user_id = (
                SELECT user_id FROM users WHERE users.user_tg_id = books.user_id
            ) WHERE user_id IS NOT NULL AND EXISTS (
                SELECT 1 FROM users WHERE user_tg_id = books.user_id
            )
        """)

        await db.execute("""
            UPDATE book_transactions SET user_id = (
                SELECT user_id FROM users WHERE users.user_tg_id = book_transactions.user_id
            ) WHERE EXISTS (
                SELECT 1 FROM users WHERE user_tg_id = book_transactions.user_id
            )
        """)

    async def add_user(self, user_tg_id: int, username: str, full_name: str, email: str | None = None):
        async with aiosqlite.connect(self.db_name) as db:
            query = """
                INSERT INTO users (user_tg_id, username, full_name, email)
                VALUES (:id, :name, :fname, :email)
                ON CONFLICT(user_tg_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name,
                    email = COALESCE(excluded.email, users.email)
            """
            params = {'id': user_tg_id, 'name': username, 'fname': full_name, 'email': email}
            await db.execute(query, params)
            await db.commit()

    async def get_user_id_by_tg(self, user_tg_id: int) -> int | None:
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                "SELECT user_id FROM users WHERE user_tg_id = :id",
                {'id': user_tg_id},
            )
            row = await cursor.fetchone()
            return row[0] if row else None

    async def is_verified_user(self, user_tg_id: int) -> bool:
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                """
                SELECT 1 FROM users
                WHERE user_tg_id = :id AND email IS NOT NULL
                UNION
                SELECT 1 FROM admins WHERE user_tg_id = :id
                """,
                {'id': user_tg_id},
            )
            return await cursor.fetchone() is not None

    async def is_admin(self, user_tg_id: int) -> bool:
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                "SELECT 1 FROM admins WHERE user_tg_id = :id",
                {'id': user_tg_id},
            )
            return await cursor.fetchone() is not None

    async def add_admin(self, user_tg_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT OR IGNORE INTO users (user_tg_id, username, full_name)
                VALUES (:id, 'Admin', 'Admin')""",
                {'id': user_tg_id},
            )
            await db.execute(
                "INSERT OR IGNORE INTO admins (user_tg_id) VALUES (:id)",
                {'id': user_tg_id},
            )
            await db.commit()
            print(f'Админ {user_tg_id} был добавлен')

    async def get_all_users(self):
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute("SELECT * FROM users")
            return await cursor.fetchall()

    async def get_all_admins(self):
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute("SELECT * FROM admins")
            return await cursor.fetchall()

    async def get_all_books(self):
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute("SELECT * FROM books")
            return await cursor.fetchall()

    async def get_all_transactions(self):
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute("SELECT * FROM book_transactions")
            return await cursor.fetchall()

    async def get_books_with_users(self):
        async with aiosqlite.connect(self.db_name) as db:
            query = """
                SELECT
                    b.book_id,
                    b.book_name,
                    b.book_author,
                    b.status,
                    u.username,
                    u.full_name
                FROM books b
                LEFT JOIN users u ON b.user_id = u.user_id
            """
            cursor = await db.execute(query)
            return await cursor.fetchall()

    async def get_book_info(self, book_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            query = """
                SELECT b.book_id, b.book_name, b.status, u.user_tg_id, u.full_name, u.username, b.book_author
                FROM books b
                LEFT JOIN users u ON b.user_id = u.user_id
                WHERE b.book_id = :id
            """
            cursor = await db.execute(query, {'id': book_id})
            return await cursor.fetchone()

    async def take_book(self, book_id: int, user_tg_id: int) -> bool:
        internal_id = await self.get_user_id_by_tg(user_tg_id)
        if not internal_id:
            return False

        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                """UPDATE books
                SET status = 'taken', user_id = :uid
                WHERE book_id = :bid AND status = 'free'""",
                {'uid': internal_id, 'bid': book_id},
            )
            if cursor.rowcount == 0:
                return False

            await db.execute(
                """INSERT INTO book_transactions (book_id, user_id, action_type)
                VALUES (:bid, :uid, 'take')""",
                {'bid': book_id, 'uid': internal_id},
            )
            await db.commit()
            return True

    async def return_book(self, book_id: int, user_tg_id: int) -> bool:
        internal_id = await self.get_user_id_by_tg(user_tg_id)
        if not internal_id:
            return False

        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                """UPDATE books
                SET status = 'free', user_id = NULL
                WHERE book_id = :bid AND user_id = :uid AND status = 'taken'""",
                {'bid': book_id, 'uid': internal_id},
            )
            if cursor.rowcount == 0:
                return False

            await db.execute(
                """INSERT INTO book_transactions (book_id, user_id, action_type)
                VALUES (:bid, :uid, 'return')""",
                {'bid': book_id, 'uid': internal_id},
            )
            await db.commit()
            return True

    async def add_book(self, book_name: str, book_author: str) -> int:
        async with aiosqlite.connect(self.db_name) as db:
            query = """
                INSERT INTO books (book_name, book_author, book_genre, book_difficulty, giver_id, user_id, status)
                VALUES (:name, :author, NULL, NULL, NULL, NULL, 'free')
            """
            params = {'name': book_name, 'author': book_author}
            cursor = await db.execute(query, params)
            await db.commit()
            return cursor.lastrowid

    async def delete_book(self, book_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("DELETE FROM books WHERE book_id = :id", {'id': book_id})
            await db.commit()

    async def reset_book_counter(self):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("DELETE FROM sqlite_sequence WHERE name='books'")
            await db.commit()
            print("Счетчик ID книг сброшен.")

    async def create_verification_code(self, user_tg_id: int, email: str, code: str):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                """INSERT INTO email_verifications (user_tg_id, email, code, created_at)
                VALUES (:uid, :email, :code, datetime('now'))
                ON CONFLICT(user_tg_id) DO UPDATE SET
                    email = excluded.email,
                    code = excluded.code,
                    created_at = datetime('now')""",
                {'uid': user_tg_id, 'email': email, 'code': code},
            )
            await db.commit()

    async def get_verification_record(self, user_tg_id: int) -> tuple[str, str, str] | None:
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(
                """SELECT code, email, created_at
                FROM email_verifications
                WHERE user_tg_id = :uid""",
                {'uid': user_tg_id},
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return row[0], row[1], row[2]

    @staticmethod
    def is_verification_fresh(created_at: str, ttl_minutes: int = VERIFICATION_TTL_MINUTES) -> bool:
        try:
            created = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
        except ValueError:
            created = datetime.strptime(created_at, '%Y-%m-%d %H:%M:%S')
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - created <= timedelta(minutes=ttl_minutes)

    async def is_verification_on_cooldown(self, user_tg_id: int, cooldown_minutes: int = VERIFICATION_TTL_MINUTES) -> bool:
        record = await self.get_verification_record(user_tg_id)
        if not record:
            return False
        _, _, created_at = record
        return self.is_verification_fresh(created_at, cooldown_minutes)

    async def delete_verification_code(self, user_tg_id: int):
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(
                "DELETE FROM email_verifications WHERE user_tg_id = :uid",
                {'uid': user_tg_id},
            )
            await db.commit()
