import os
import smtplib
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")

print(f"Хост: {SMTP_HOST}")
print(f"Порт: {SMTP_PORT}")
print(f"Юзер: {SMTP_USER}")

try:
    server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, local_hostname="localhost")

    print("Подключено к серверу...")

    if SMTP_PORT == 587:
        server.starttls()
        print("Шифрование включено...")

    print("Попытка логина...")
    server.login(SMTP_USER, SMTP_PASSWORD)

    print("✅ УСПЕХ! Настройки верны.")
    server.quit()
except Exception as e:
    print(f"❌ ОШИБКА: {e}")
