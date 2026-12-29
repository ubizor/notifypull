import asyncio
import json
import os
import re
import sys
import time
import urllib.request
import urllib.parse

from telethon import TelegramClient, functions, types
from telethon.sessions import StringSession

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]
BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
BOT_CHAT_ID = os.environ.get("BOT_CHAT_ID", "-1005956273566")
SOURCE_CHAT = os.environ.get("SOURCE_CHAT", "avanmarketchat")
NOTIFY_ID = int(os.environ.get("NOTIFY_ID", "5956273566"))
STATE_FILE = os.environ.get("STATE_FILE", "state.json")

TOPIC_HINTS = (
    "вывод", "вывести", "вывед", "пополн", "оплат", "продаж", "продать",
    "продают", "купить", "покупк", "деньги", "баланс", "киви", "qiwi",
    "карт", "комисси", "пришл", "приходят", "дошл", "верифик",
    "трейд", "trade", "обмен", "сайт", "транзакц", "крипт",
    "выплат", "заказ", "покупк", "аккаунт на сайте", "возврат",
    "баннер", "реклам", "сотруднич", "партнер", "партнёр", "реферал", "промо",
    "промокод", "промик", "розыгрыш", "конкурс", "выпад", "дроп",
    "саппорт", "поддержк", "ивент", "моменталк", "оборот", "одобр",
    "кидает", "скам", "технически", "развод", "легит", "легал",
)

QUESTION_HINTS = (
    "?", "почему", "когда", "сколько", "где ", "куда",
    "что делать", "можно ли", "есть ли", "кто-нибудь", "кто нибудь",
    "подскаж", "помоги", "не могу", "не получается", "не работает",
    "не пришл", "не приходит", "не дошл", "не выводит", "не даёт",
    "не дает", "не заходит", "ошибк", "кто знает", "как долго",
    "к кому", "куда обращаться", "хотел узнать", "хотела узнать",
    "интересно", "расскажите", "нужен", "нужна", "нужно", "как получить",
    "где взять", "кто-то", "кто то",
)


STRONG_HINTS = (
    "не пришл", "не дошл", "не работает", "не могу", "не получается",
    "не вывод", "зависл", "обман", "верните", "сломал", "пропали",
    "не заходит", "не пополн", "не открыва",
)

NEWCOMER_MAX_MSGS = 15


def looks_like_question(text: str) -> bool:
    t = text.lower()
    return any(h in t for h in TOPIC_HINTS) and any(h in t for h in QUESTION_HINTS)


LAUGH_TOKENS = ("хд", "хах", "ахах", "хаха", "кек", "лол", "xd", "хх", "ыыы")


def is_strong(text: str) -> bool:
    t = text.lower()
    return any(h in t for h in STRONG_HINTS)


def is_joking(text: str) -> bool:
    t = text.lower()
    if ")))" in t or "))))" in t or ")))" in t:
        return True
    words = set(re.findall(r"[a-zа-яё0-9]+", t))
    return bool(words & set(LAUGH_TOKENS))


AI_PROMPT = """Ты фильтруешь сообщения из чата покупателей маркетплейса скинов Avan Market (CS2/Dota2/Rust).
Задача: решить, является ли сообщение НАСТОЯЩИМ вопросом или проблемой пользователя по работе сервиса.
ЖЁСТКОЕ ПРАВИЛО: любое сообщение, где упоминается баннер, нарезки, клипы или реклама сервиса, считается важным, даже если выглядит как разговор.
Считается важным: вопросы про пополнение, вывод, продажу, покупку, оплату, верификацию, промокоды, розыгрыши, бонусы, ошибки сайта, деньги не пришли, сотрудничество/баннеры/партнёрку/рефералку, как что-то сделать на сайте, ивенты и мероприятия, качество и скорость поддержки, вопросы доверия сервису (не кидает ли, не развод ли), одобрение/модерация фото, технические работы.
Вопросы, которыми пользователи обмениваются между собой в разговоре, ТОЖЕ считаются важными, если они про работу сервиса (пополнение, вывод, продажа, сроки, ошибки).
КЛЮЧЕВОЕ РАЗЛИЧИЕ: важно только если это ВОПРОС или ПРОБЛЕМА, требующая ответа. Просто разговор пользователей про свои покупки, продажи, депозиты и выводы, где никто ни о чём не спрашивает и ни на что не жалуется — НЕ важно, даже если там слова «вывод», «деп», «продал», «купил». Пользователи часто обсуждают свои сделки и игры между собой — это не вопросы к сервису.
НЕ считается важным: болтовня и шутки не по теме сервиса, оффтоп, обсуждение елок/фоток/городов/погоды, реклама самими пользователями, флуд, общие разговоры про скины без вопроса про сервис, упоминания других площадок, обсуждение своих сделок/депов/выводов без вопроса, советы друг другу («выводи лучше», «на вывод пора»), цены на скины без вопроса про работу сервиса.
Примеры важного: «Игнор от саппорта час, норма?» -> да. «можно ли на белорусскую карту бабки вывести» -> да. «подскажите где канал для нарезчиков с баннером маркета?» -> да. «На нг будет ивент?» -> да. «Я продаю скины и нужен промокод» -> да. «сколько ждать первый вывод» -> да. «не приходят деньги на карту уже сутки что делать» -> да.
Примеры мусора: «шикарнейшая елка» -> нет. «гирлянда как сетка хд» -> нет. «я очень рад что 5 баксов выиграл» -> нет. «выводи лучше» -> нет. «на вывод пора» -> нет. «А я за 2100 вывел» -> нет. «Хз хочу депнуть какой нож вывести» -> нет. «С кайфом на ласт деньги депаем» -> нет. «А че этот скин продается за 2300» -> нет.
Ответь одним словом: да или нет.

Сообщение: «%s»"""


BATCH_PROMPT = AI_PROMPT[:AI_PROMPT.find("Ответь одним словом")] + """Ниже пронумерованные сообщения. Для КАЖДОГО ответь отдельной строкой в формате «номер да» или «номер нет», без пояснений и лишнего текста. Пример ответа:
1 нет
2 да

Сообщения:
%s"""


def keyword_fallback(text: str) -> bool:
    return looks_like_question(text) and not (is_joking(text) and not is_strong(text))


def ai_batch_verdicts(texts):
    """Returns list[bool] len(texts), using keyword fallback per-message on failure."""
    if not GEMINI_KEY or not texts:
        return [keyword_fallback(t) for t in texts]
    numbered = "\n".join(f"{i+1}. «{t[:300]}»" for i, t in enumerate(texts))
    body = json.dumps({
        "contents": [{"parts": [{"text": BATCH_PROMPT % numbered}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 2000},
    }).encode()
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "gemini-3.5-flash-lite:generateContent?key=" + GEMINI_KEY)
    out = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json"})
            resp = json.loads(urllib.request.urlopen(req, timeout=60).read())
            out = resp["candidates"][0]["content"]["parts"][0]["text"]
            break
        except Exception as e:
            wait = 15 * (attempt + 1)
            print(f"AI batch error (try {attempt+1}), retry in {wait}s: {e}", flush=True)
            time.sleep(wait)
    verdicts = []
    if out:
        found = {}
        for line in out.lower().splitlines():
            m = re.match(r"^\s*(\d+)\D{0,3}(да|нет)", line.strip())
            if m:
                found[int(m.group(1))] = m.group(2) == "да"
        for i in range(len(texts)):
            verdicts.append(found.get(i + 1))
    else:
        verdicts = [None] * len(texts)
    result = []
    for i, v in enumerate(verdicts):
        if v is None:
            v = keyword_fallback(texts[i])
            print(f"  AI missing for #{i+1}, keyword fallback", flush=True)
        result.append(v)
    return result


async def main():
    with open(STATE_FILE) as f:
        state = json.load(f)
    last_id = state.get("last_id", 0)

    client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)
    await client.connect()
    if not await client.is_user_authorized():
        print("NOT_AUTHORIZED", flush=True)
        sys.exit(1)

    me = await client.get_me()
    src = await client.get_entity(SOURCE_CHAT)

    notify = None
    async for d in client.iter_dialogs():
        if d.is_channel and d.entity.id == NOTIFY_ID:
            notify = d.entity
            break
    if notify is None:
        print("NOTIFY_CHANNEL_NOT_FOUND", flush=True)
        sys.exit(1)

    admin_ids = {p.id for p in await client.get_participants(
        src, filter=types.ChannelParticipantsAdmins())}
    admin_ids.add(me.id)

    msgs = []
    async for m in client.iter_messages(src, min_id=last_id, limit=300):
        msgs.append(m)
    msgs.reverse()

    max_id = last_id
    candidates = []
    for m in msgs:
        if m.id > max_id:
            max_id = m.id
        if not isinstance(m, types.Message) or m.action is not None:
            continue
        text = m.raw_text or ""
        if len(text.strip()) < 3 or len(text) > 300:
            continue
        sender = await m.get_sender()
        if sender is None or getattr(sender, "bot", False):
            continue
        if sender.id in admin_ids:
            continue
        counts = state.setdefault("counts", {})
        key = str(sender.id)
        counts[key] = counts.get(key, 0) + 1
        candidates.append((m, text, sender))

    forwarded = 0
    CHUNK = 25
    for start in range(0, len(candidates), CHUNK):
        chunk = candidates[start:start + CHUNK]
        texts = [c[1] for c in chunk]
        verdicts = ai_batch_verdicts(texts)
        for (m, text, sender), verdict in zip(chunk, verdicts):
            print(f"  AI {'YES' if verdict else 'no '}: {text[:90]!r}", flush=True)
            if not verdict or forwarded >= 20:
                continue
            name = getattr(sender, "username", None) or getattr(sender, "first_name", "anon")
            link = f"https://t.me/{SOURCE_CHAT}/{m.id}"
            body = f"❓ <b>{name}</b>:\n{text[:800]}\n\n<a href=\"{link}\">Открыть в чате</a>"
            if BOT_TOKEN:
                print("  -> FORWARDED", flush=True)
                payload = urllib.parse.urlencode({
                    "chat_id": BOT_CHAT_ID,
                    "text": body,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": "true",
                }).encode()
                req = urllib.request.Request(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", data=payload)
                urllib.request.urlopen(req, timeout=30).read()
            else:
                await client.send_message(notify, body, parse_mode="html", link_preview=False)
            forwarded += 1

    await client.disconnect()

    state["last_id"] = max_id
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)
    print(f"checked up to {max_id}, forwarded {forwarded}")


asyncio.run(main())
