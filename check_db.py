# check_db.py
import asyncio
from database import Database

# Имя базы данных должно совпадать с тем, что в bot.py
DB_NAME = "library.db"

async def main():
    db = Database(DB_NAME)

    print("\n--- 📚 СОСТОЯНИЕ БАЗЫ ДАННЫХ ---\n")

    # 1. Пользователи
    users = await db.get_all_users()
    print(f"👥 ПОЛЬЗОВАТЕЛИ (Всего: {len(users)}):")
    if users:
        print(f"{'ID':<5} | {'TG ID':<12} | {'Username':<20} | {'Имя'}")
        print("-" * 60)
        for u in users:
            # u[0]=id, u[1]=tg_id, u[2]=username, u[3]=full_name
            print(f"{u[0]:<5} | {u[1]:<12} | {str(u[2]):<20} | {u[3]}")
    else:
        print("Пользователей пока нет.")

    print("\n")

    # 2. Админы
    admins = await db.get_all_admins()
    print(f"🛡 АДМИНИСТРАТОРЫ (Всего: {len(admins)}):")
    if admins:
        for a in admins:
            print(f"ID админа: {a[0]}, TG ID: {a[1]}")
    else:
        print("Админов нет.")

    print("\n")

    # 3. Книги
    books = await db.get_all_books()
    print(f"📖 КНИГИ (Всего: {len(books)}):")
    if books:
        print(f"{'ID':<5} | {'Название':<30} | {'Статус':<10} | {'ID владельца'}")
        print("-" * 70)
        for b in books:
            # b[0]=id, b[1]=name, ..., b[7]=status, b[6]=user_id
            owner = b[6] if b[6] else "На полке"
            print(f"{b[0]:<5} | {b[1][:30]:<30} | {b[7]:<10} | {owner}")
    else:
        print("Книг нет.")

    print("\n")

    # 4. История действий
    transactions = await db.get_all_transactions()
    print(f"📜 ИСТОРИЯ ДЕЙСТВИЙ (Всего: {len(transactions)}):")
    if transactions:
        print(f"{'ID':<5} | {'Книга ID':<10} | {'User ID':<10} | {'Действие':<10} | {'Время'}")
        print("-" * 60)
        for t in transactions:
            # t[0]=id, t[1]=book_id, t[2]=user_id, t[3]=action, t[4]=time
            print(f"{t[0]:<5} | {t[1]:<10} | {t[2]:<10} | {t[3]:<10} | {t[4]}")
    else:
        print("История пуста.")

    print("\n--- КОНЕЦ ОТЧЕТА ---\n")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


