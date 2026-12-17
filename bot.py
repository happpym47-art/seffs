"""Средство запуска своего демо в личном чате бота. Python 3.10+."""
import json
import logging
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

log = logging.getLogger("launcher")
COMMANDS = frozenset({"/start", "/app", "/help"})

def parse_config(env):
    token = env.get("9266013035:AAFz9hwBBq0-ihtOp-GsaUMchTM8Gf6PegA", "").strip()
    url = env.get("https://whg130550.samp.date", "").strip()
    owner = env.get("6309656889", "").strip()
    if not re.fullmatch(r"[0-9]{5,}:[A-Za-z0-9_-]{20,}", token):
        raise ValueError("Укажи токен своего бота в переменной BOT_TOKEN.")
    try:
        p = urlsplit(url)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.fragment:
            raise ValueError
        _ = p.port
        if p.hostname in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError
    except ValueError:
        raise ValueError("MINI_APP_URL должен указывать на доступный HTTPS-адрес демо.") from None
    if owner and (not owner.isdecimal() or not 1 <= int(owner) < 2**53):
        raise ValueError("OWNER_USER_ID должен быть положительным числовым ID.")
    return token, url, (int(owner) if owner else None)

class APIError(Exception):
    def __init__(self, code, retry_after=0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(f"Код API: {code}")

def api_call(token, method, params, timeout=35):
    req = Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        data=json.dumps(params, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as response:
            data = json.load(response)
    except HTTPError as exc:
        # Не журналируем URL, тело запроса, сообщения, токен или user ID.
        try:
            payload = json.loads(exc.read(65536))
            retry = int(payload.get("parameters", {}).get("retry_after", 0))
        except (ValueError, TypeError, AttributeError):
            retry = 0
        raise APIError(exc.code, retry) from None
    except (URLError, TimeoutError, ValueError):
        raise APIError(0) from None
    if not isinstance(data, dict) or not data.get("ok"):
        raise APIError(0)
    return data["result"]

def response_for(update, url, owner=None):
    msg = update.get("message", {})
    if not isinstance(msg, dict):
        return None
    sender, chat = msg.get("from", {}), msg.get("chat", {})
    if not isinstance(sender, dict) or not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    sender_id, chat_id = sender.get("id"), chat.get("id")
    if sender.get("is_bot") or not isinstance(sender_id, int) or chat_id != sender_id:
        return None
    if owner is not None and owner != sender_id:
        return None
    content = msg.get("text", "")
    if not isinstance(content, str):
        return None
    raw = content.strip().split(maxsplit=1)
    if not raw or raw[0].lower() not in COMMANDS:
        return None
    return {
        "chat_id": chat_id,
        "text": "Открой мастерскую: собери коллекцию вымышленных подарков и улучшай предметы. Это демо без платежей.",
        "reply_markup": {"inline_keyboard": [[{"text": "Открыть мастерскую", "web_app": {"url": url}}]]},
        "link_preview_options": {"is_disabled": True},
    }

def run(token, url, owner):
    offset = 0
    log.info("Лаунчер запущен. Для остановки нажми Ctrl+C.")
    while True:
        try:
            updates = api_call(token, "getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message"]})
            for update in updates:
                reply = response_for(update, url, owner)
                if reply is not None:
                    try:
                        api_call(token, "sendMessage", reply)
                    except APIError as exc:
                        if exc.code not in {400,403}: raise
                offset = update["update_id"] + 1
        except APIError as exc:
            if exc.code in {401, 409}:
                log.error("Не удалось запустить: проверь токен и останови другой процесс этого бота или сними webhook.")
                return 1
            log.warning("Сбой связи. Повтор позже. Код %s.", exc.code)
            time.sleep(max(3, min(3600, exc.retry_after)))
    return 0

def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        return run(*parse_config(os.environ))
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        return 0

if __name__ == "__main__":
    raise SystemExit(main())
