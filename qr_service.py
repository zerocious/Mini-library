import io

import qrcode

BOOK_PAYLOAD_PREFIX = "book_"


def build_book_deep_link(bot_username: str, book_id: int) -> str:
    return f"https://t.me/{bot_username}?start={BOOK_PAYLOAD_PREFIX}{book_id}"


def parse_book_payload(args: str | None) -> int | None:
    if not args or not args.startswith(BOOK_PAYLOAD_PREFIX):
        return None

    book_id_str = args[len(BOOK_PAYLOAD_PREFIX):]
    if not book_id_str.isdigit():
        return None

    book_id = int(book_id_str)
    if book_id <= 0:
        return None

    return book_id


def generate_qr_png(url: str) -> bytes:
    qr = qrcode.QRCode(box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
