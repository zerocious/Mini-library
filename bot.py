import asyncio
import html
import os
import secrets

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BufferedInputFile, KeyboardButton, ReplyKeyboardMarkup
from dotenv import load_dotenv
from email_validator import EmailNotValidError, validate_email

from database import Database, VERIFICATION_TTL_MINUTES
from email_service import send_verification_email
from qr_service import build_book_deep_link, generate_qr_png, parse_book_payload

# --- Configuration ---
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DB_NAME = "library.db"
ADMIN_ID_RAW = os.getenv("ADMIN_ID")
ALLOWED_DOMAIN = "edu.misis.ru"

if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN is not set in .env")

ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW else None

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
db = Database(DB_NAME)
bot_username: str | None = None


class AddBookStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_author = State()


class TakeBookStates(StatesGroup):
    waiting_for_book_id = State()


class DeleteBookStates(StatesGroup):
    waiting_for_book_id = State()


class AuthStates(StatesGroup):
    waiting_for_email = State()
    waiting_for_code = State()


def get_main_keyboard():
    kb = [
        [KeyboardButton(text="📚 Каталог"), KeyboardButton(text="📖 Взять/Вернуть книгу")],
        [KeyboardButton(text="➕ Добавить книгу"), KeyboardButton(text="🆘 Тех. поддержка")],
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def validate_corporate_email(email: str) -> tuple[bool, str]:
    try:
        normalized = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        return False, "❌ Некорректный формат email. Попробуйте снова."

    domain = normalized.split("@")[-1]
    if domain != ALLOWED_DOMAIN:
        return False, f"⛔ Разрешена только почта домена @{ALLOWED_DOMAIN}."

    return True, normalized


async def require_verified(message: types.Message) -> bool:
    if await db.is_verified_user(message.from_user.id):
        return True
    await message.answer("Для доступа к библиотеке необходимо пройти верификацию: /start")
    return False


async def handle_book_action(
    message: types.Message,
    book_id: int,
    *,
    show_keyboard: bool = False,
) -> None:
    user_tg_id = message.from_user.id
    reply_kwargs = {'reply_markup': get_main_keyboard()} if show_keyboard else {}

    if not await db.get_user_id_by_tg(user_tg_id):
        await db.add_user(
            message.from_user.id,
            message.from_user.username,
            message.from_user.full_name,
        )

    book_info = await db.get_book_info(book_id)

    if not book_info:
        await message.answer("Книги с таким ID нету :( ", **reply_kwargs)
        return

    _, b_name, b_status, b_holder_tg_id, b_holder_name, b_holder_username, _ = book_info

    if b_status == 'free':
        if await db.take_book(book_id, user_tg_id):
            await message.answer('Книга взята! 😊', **reply_kwargs)
        else:
            await message.answer('Книга уже была взята другим пользователем.', **reply_kwargs)

    elif b_status == 'taken' and user_tg_id == b_holder_tg_id:
        if await db.return_book(book_id, user_tg_id):
            await message.answer(f'Вы вернули книгу {b_name}. Спасибо!', **reply_kwargs)
        else:
            await message.answer('Не удалось вернуть книгу. Попробуйте снова.', **reply_kwargs)

    elif b_status == 'taken':
        holder_info = f'@{b_holder_username}' if b_holder_username else b_holder_name
        await message.answer(f'Книга {b_name} уже взята {holder_info}', **reply_kwargs)


async def send_book_qr(message: types.Message, book_id: int, book_name: str, book_author: str) -> None:
    if not bot_username:
        await message.answer("⚠️ QR-код недоступен: имя бота не загружено.")
        return

    url = build_book_deep_link(bot_username, book_id)
    png = generate_qr_png(url)
    photo = BufferedInputFile(png, filename=f"book_{book_id}.png")
    caption = (
        f"QR-код для книги #{book_id}\n"
        f"{book_name} — {book_author}\n\n"
        f"Напечатайте и приклейте на книгу. "
        f"Сканирование открывает бота и автоматически берёт или возвращает книгу."
    )
    await message.answer_photo(photo, caption=caption)


@dp.message(CommandStart(), ~StateFilter(AuthStates))
async def cmd_start(message: types.Message, state: FSMContext, command: CommandObject):
    full_name = message.from_user.full_name
    book_id = parse_book_payload(command.args)

    if command.args and book_id is None:
        await message.answer("❌ Неверный QR-код. Обратитесь к администратору.")
        return

    if book_id and await db.is_verified_user(message.from_user.id):
        await state.clear()
        await handle_book_action(message, book_id, show_keyboard=True)
        return

    await state.clear()

    if book_id:
        await state.update_data(pending_book_id=book_id)
        await message.answer(
            f"Привет, {full_name}! 👋\n"
            f"Для взятия книги необходима корпоративная почта.\n\n"
            f"Введи свою корпоративную почту МИСИС."
        )
        await state.set_state(AuthStates.waiting_for_email)
        return

    if await db.is_verified_user(message.from_user.id):
        await message.answer(
            f"С возвращением, {full_name}!",
            reply_markup=get_main_keyboard(),
        )
        return

    await message.answer(
        f"Привет, {full_name}! 👋\n"
        f"Для доступа к библиотеке необходима корпоративная почта.\n\n"
        f"Введи свою корпоративную почту МИСИС."
    )
    await state.set_state(AuthStates.waiting_for_email)


async def main():
    global bot_username

    await db.create_tables()

    me = await bot.get_me()
    bot_username = me.username

    if ADMIN_ID:
        await db.add_admin(ADMIN_ID)

    print('Бот запущен')
    await dp.start_polling(bot)


@dp.message(AuthStates.waiting_for_email)
async def process_email(message: types.Message, state: FSMContext):
    email = message.text.strip()
    is_valid, result = validate_corporate_email(email)
    if not is_valid:
        await message.answer(result)
        return

    email = result

    if await db.is_verification_on_cooldown(message.from_user.id):
        await message.answer(
            f"⏳ Код уже был отправлен. Подождите {VERIFICATION_TTL_MINUTES} минут перед повторной отправкой."
        )
        await state.set_state(AuthStates.waiting_for_code)
        return

    code = "".join(secrets.choice('0123456789') for _ in range(5))

    await message.answer("📧 Отправляю код подтверждения...")
    await db.create_verification_code(message.from_user.id, email, code)

    success, msg = await send_verification_email(email, code)

    if success:
        await message.answer("Код был успешно отправлен на корпоративную почту.")
        await state.set_state(AuthStates.waiting_for_code)
    else:
        await message.answer(f"⚠️ Не удалось отправить письмо. Ошибка: {msg}")
        await state.set_state(AuthStates.waiting_for_email)


@dp.message(AuthStates.waiting_for_code)
async def process_code(message: types.Message, state: FSMContext):
    user_code = message.text.strip()
    record = await db.get_verification_record(message.from_user.id)

    if not record:
        await message.answer("❌ Ошибка сессии. Начните заново: /start")
        await state.clear()
        return

    stored_code, email, created_at = record

    if not db.is_verification_fresh(created_at):
        await db.delete_verification_code(message.from_user.id)
        await message.answer("❌ Код истёк. Начните заново: /start")
        await state.clear()
        return

    if user_code == stored_code:
        await db.add_user(
            message.from_user.id,
            message.from_user.username,
            message.from_user.full_name,
            email=email,
        )
        await db.delete_verification_code(message.from_user.id)

        user_data = await state.get_data()
        pending_book_id = user_data.get('pending_book_id')

        await message.answer(
            'Добро пожаловать в библиотеку! Можете сканировать qr-код',
            reply_markup=get_main_keyboard(),
        )
        await state.clear()

        if pending_book_id:
            await handle_book_action(message, int(pending_book_id), show_keyboard=True)
    else:
        await message.answer('❌ Неверный код. Попробуйте еще раз.')


@dp.message(F.text == "📚 Каталог", ~StateFilter(AuthStates))
async def btn_catalog(message: types.Message):
    if not await require_verified(message):
        return
    await cmd_show_catalogue(message)


@dp.message(F.text == "📖 Взять/Вернуть книгу", ~StateFilter(AuthStates))
async def btn_take(message: types.Message, state: FSMContext):
    if not await require_verified(message):
        return
    await cmd_take_book(message, state)


@dp.message(F.text == "🆘 Тех. поддержка", ~StateFilter(AuthStates))
async def btn_support(message: types.Message):
    await message.answer("Если у вас возникли проблемы, напишите админу: @zerocious\n")


@dp.message(F.text == "➕ Добавить книгу", ~StateFilter(AuthStates))
async def btn_add_book(message: types.Message, state: FSMContext):
    if not await require_verified(message):
        return
    await message.answer("📚 Введите название книги:")
    await state.set_state(AddBookStates.waiting_for_name)


@dp.message(Command("delete_book"), ~StateFilter(AuthStates))
async def cmd_delete_book(message: types.Message, state: FSMContext):
    if not await require_verified(message):
        return
    if not await db.is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для удаления книг.")
        return

    await message.answer("🗑 Введите ID книги, которую нужно удалить:")
    await state.set_state(DeleteBookStates.waiting_for_book_id)


@dp.message(Command("book_qr"), ~StateFilter(AuthStates))
async def cmd_book_qr(message: types.Message, command: CommandObject):
    if not await require_verified(message):
        return
    if not await db.is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для этой команды.")
        return

    if not command.args or not command.args.isdigit():
        await message.answer("Использование: /book_qr <ID книги>")
        return

    book_id = int(command.args)
    book_info = await db.get_book_info(book_id)

    if not book_info:
        await message.answer("❌ Книги с таким ID не существует.")
        return

    _, book_name, _, _, _, _, book_author = book_info
    await send_book_qr(message, book_id, book_name, book_author or "")


@dp.message(Command("reset_id"), ~StateFilter(AuthStates))
async def cmd_reset_id(message: types.Message):
    if not await require_verified(message):
        return
    if not await db.is_admin(message.from_user.id):
        await message.answer("Нет прав.")
        return

    books = await db.get_all_books()
    if len(books) == 0:
        await db.reset_book_counter()
        await message.answer("✅ Счетчик ID сброшен до 1.")
    else:
        await message.answer("⛔ Нельзя сбросить ID: в библиотеке есть книги.")


@dp.message(DeleteBookStates.waiting_for_book_id)
async def process_delete_book(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ Введите корректный ID (число).")
        return

    book_id = int(message.text)
    book_info = await db.get_book_info(book_id)

    if not book_info:
        await message.answer("❌ Книги с таким ID не существует.")
    elif book_info[2] == 'taken':
        await message.answer("⛔ Нельзя удалить книгу, пока она у кого-то на руках.")
    else:
        await db.delete_book(book_id)
        await message.answer(f'✅ Книга "{book_info[1]}" (ID: {book_id}) была удалена из базы.')

    await state.clear()


@dp.message(Command("take_book"), ~StateFilter(AuthStates))
async def cmd_take_book(message: types.Message, state: FSMContext):
    if not await require_verified(message):
        return
    await message.answer("Введите ID книги для взятия: ")
    await state.set_state(TakeBookStates.waiting_for_book_id)


@dp.message(TakeBookStates.waiting_for_book_id)
async def process_take_book(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer('Неверный ввод. Попробуйте снова.')
        return

    book_id = int(message.text)
    await handle_book_action(message, book_id)
    await state.clear()


@dp.message(Command("catalogue"), ~StateFilter(AuthStates))
async def cmd_show_catalogue(message: types.Message):
    if not await require_verified(message):
        return

    books = await db.get_books_with_users()

    if not books:
        await message.answer('Книги отсутствуют :( ')
        return

    response = "📚 <b>КАТАЛОГ КНИГ</b>\n\n"

    for book in books:
        book_id, book_name, book_author, status, username, full_name = book

        safe_name = html.escape(book_name or '')
        safe_author = html.escape(book_author or '')

        if status == 'free':
            status_text = "🟢 Свободна"
        elif username:
            status_text = f"🔴 Занята (у @{html.escape(username)})"
        else:
            status_text = f"🔴 Занята (у {html.escape(full_name or 'неизвестно')})"

        response += f'{book_id} | {safe_name} | {safe_author} | {status_text}\n'

    await message.answer(response, parse_mode='HTML')


@dp.message(Command("add_book"), ~StateFilter(AuthStates))
async def cmd_add_book(message: types.Message, state: FSMContext):
    if not await require_verified(message):
        return
    await message.answer("📖 Режим добавления книги.\n\nВведите <b>название книги</b>:", parse_mode="HTML")
    await state.set_state(AddBookStates.waiting_for_name)


@dp.message(AddBookStates.waiting_for_name)
async def process_book_name(message: types.Message, state: FSMContext):
    await state.update_data(book_title=message.text)
    await message.answer('✍️ Введите автора книги:')
    await state.set_state(AddBookStates.waiting_for_author)


@dp.message(AddBookStates.waiting_for_author)
async def process_book_author(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    book_name = user_data['book_title']
    book_author = message.text

    book_id = await db.add_book(book_name, book_author)
    await state.clear()
    await message.answer('Все данные успешно введены! Можете продолжать пользоваться ботом.')
    await send_book_qr(message, book_id, book_name, book_author)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('бот остановлен')
