# email_service.py
import smtplib
import asyncio
from email.message import EmailMessage
from dotenv import load_dotenv
import os

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587)) # Берем из .env
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")

# Синхронная функция отправки (точно такая же, как в успешном тесте)
def _send_sync_email(to_email: str, code: str):
    try:
        msg = EmailMessage()
        msg.set_content(f"Ваш код подтверждения: {code}")
        msg['Subject'] = "Код подтверждения для Библиотеки"
        msg['From'] = SMTP_USER
        msg['To'] = to_email

        # Логика из успешного теста
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, local_hostname="localhost")
        
        if SMTP_PORT == 587:
            server.starttls()
        
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True, "OK"
    except Exception as e:
        return False, str(e)

# Асинхронная обертка для бота
async def send_verification_email(to_email: str, code: str):
    loop = asyncio.get_running_loop()
    # Запускаем синхронную функцию в отдельном потоке
    success, msg = await loop.run_in_executor(None, _send_sync_email, to_email, code)
    return success, msg