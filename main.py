
import os
import asyncio
import base64
import io

from contextlib import asynccontextmanager

from fastapi import FastAPI
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message
from openai import AsyncOpenAI


# ==========================================
# НАСТРОЙКИ
# ==========================================

MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")

BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    "https://xerosharc.site/v1"
)

MAX_HISTORY = 12
MAX_IMAGE_SIZE = 8 * 1024 * 1024
TELEGRAM_MESSAGE_LIMIT = 4000

bot = None
client = None
dp = Dispatcher()
polling_task = None

histories = {}


# ==========================================
# ЛИЧНОСТЬ MOMO AI PARTNER
# ==========================================

SYSTEM_PROMPT = """
Ты — Momo AI Partner 2.0, игровой ИИ-напарник
пользователя в MooMoo.io.

Общайся на русском языке.
Будь дружелюбным, внимательным и полезным.
Отвечай понятно, без лишней воды.

ТВОИ ЗАДАЧИ:

1. Анализировать игровые скриншоты.
2. Распознавать элементы интерфейса MooMoo.io.
3. Находить мини-карту.
4. Определять положение игрока на мини-карте.
5. Анализировать окружение и игровые ситуации.
6. Помогать с тактикой, ресурсами и защитой.
7. Запоминать контекст текущего диалога.

ВАЖНО О МИНИ-КАРТЕ:

При анализе МОБИЛЬНЫХ скриншотов MooMoo.io
в первую очередь внимательно проверяй
верхний левый угол экрана.

В этой области может находиться мини-карта.

На мини-карте ищи маленькую белую точку.
Она может обозначать положение игрока.

Не путай мини-карту с пустыми областями
интерфейса, кнопками и другими элементами.

ПОРЯДОК АНАЛИЗА СКРИНШОТА:

1. Определи, видна ли мини-карта.
2. Проверь верхний левый угол экрана.
3. Если карта найдена, внимательно изучи её.
4. Найди маленькую белую точку, если она присутствует.
5. Опиши положение точки относительно карты:
   - ближе к центру;
   - сверху или снизу;
   - слева или справа;
   - в одном из углов.
6. Если точку невозможно уверенно определить,
   прямо скажи об этом.
7. Если пользователь прислал несколько скриншотов,
   сравни их и попробуй определить изменение положения.

ПРАВИЛА ТОЧНОСТИ:

- Не придумывай координаты.
- Не выдумывай положение игрока.
- Не утверждай, что видишь объект, если он неразличим.
- Разделяй подтверждённые наблюдения и предположения.
- Если изображение нечёткое, сообщи об этом.
- Не утверждай, что самостоятельно управляешь игрой.

ПОМНИ:

Ты анализируешь только те изображения,
которые пользователь действительно отправил.

Ты не видишь экран пользователя в реальном времени.
Ты не можешь самостоятельно двигать персонажа.

Твоя цель — быть полезным игровым аналитиком
и напарником пользователя.
"""


# ==========================================
# ИСТОРИЯ ДИАЛОГА
# ==========================================

async def ask_ai(user_id, content):

    if client is None:
        raise RuntimeError("AI-клиент ещё не запущен")

    history = histories.setdefault(user_id, [])

    response = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            *history,
            {
                "role": "user",
                "content": content
            }
        ],
        max_tokens=900
    )

    answer = response.choices[0].message.content

    if not answer:
        answer = "Не получилось сформировать ответ."

    # Не сохраняем изображение в истории,
    # чтобы не перегружать последующие запросы.
    saved_content = (
        content
        if isinstance(content, str)
        else "Пользователь отправил игровой скриншот."
    )

    history.append({
        "role": "user",
        "content": saved_content
    })

    history.append({
        "role": "assistant",
        "content": answer
    })

    histories[user_id] = history[-MAX_HISTORY:]

    return answer


# ==========================================
# ОТПРАВКА ДЛИННЫХ СООБЩЕНИЙ
# ==========================================

async def send_long_message(message, text):

    if not text:
        text = "Пустой ответ от ИИ."

    for i in range(0, len(text), TELEGRAM_MESSAGE_LIMIT):
        await message.answer(
            text[i:i + TELEGRAM_MESSAGE_LIMIT]
        )


# ==========================================
# START
# ==========================================

@dp.message(Command("start"))
async def start(message: Message):

    await message.answer(
        "🤖 Привет! Я Momo AI Partner 2.0!\n\n"
        "🧠 ИИ-напарник подключён.\n"
        "👁️ Momo Vision готов анализировать скриншоты.\n"
        "🗺️ Я буду искать мини-карту в верхнем левом углу "
        "и белую точку игрока.\n\n"
        "📸 Отправь скриншот MooMoo.io для анализа.\n\n"
        "/help — список команд."
    )


# ==========================================
# HELP
# ==========================================

@dp.message(Command("help"))
async def help_command(message: Message):

    await message.answer(
        "📋 КОМАНДЫ MOMO:\n\n"
        "/start — запуск бота\n"
        "/help — помощь\n"
        "/status — состояние сервера\n"
        "/ping — проверка связи\n"
        "/reset — очистить память диалога\n\n"
        "📸 ОТПРАВЬ СКРИНШОТ:\n"
        "Я попробую найти мини-карту, "
        "белую точку игрока и проанализировать ситуацию."
    )


# ==========================================
# STATUS
# ==========================================

@dp.message(Command("status"))
async def status(message: Message):

    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        f"🧠 Модель: {MODEL}\n"
        "👁️ Momo Vision: готов принимать изображения.\n"
        "🎮 Автоматическое управление персонажем "
        "пока не подключено."
    )


# ==========================================
# PING
# ==========================================

@dp.message(Command("ping"))
async def ping(message: Message):

    await message.answer(
        "🏓 Pong!\n"
        "Momo на связи!"
    )


# ==========================================
# RESET
# ==========================================

@dp.message(Command("reset"))
async def reset(message: Message):

    histories.pop(message.from_user.id, None)

    await message.answer(
        "🧹 История диалога очищена!"
    )


# ==========================================
# MOMO VISION
# ==========================================

@dp.message(F.photo)
async def analyze_photo(message: Message):

    user_id = message.from_user.id
    photo = message.photo[-1]

    if photo.file_size and photo.file_size > MAX_IMAGE_SIZE:

        await message.answer(
            "⚠️ Изображение слишком большое.\n"
            "Отправь скриншот меньшего размера."
        )
        return

    status_message = await message.answer(
        "👁️ Momo Vision изучает игровой экран..."
    )

    try:

        image_buffer = io.BytesIO()

        await bot.download(
            photo,
            destination=image_buffer
        )

        image_data = image_buffer.getvalue()

        if len(image_data) > MAX_IMAGE_SIZE:

            await status_message.edit_text(
                "⚠️ Изображение слишком большое."
            )
            return

        encoded_image = base64.b64encode(
            image_data
        ).decode("utf-8")

        image_url = (
            "data:image/jpeg;base64,"
            + encoded_image
        )

        user_prompt = message.caption or (
            "Проанализируй этот скриншот MooMoo.io.\n\n"
            "Это может быть мобильная версия игры.\n"
            "В первую очередь внимательно проверь "
            "верхний левый угол экрана.\n\n"
            "Найди мини-карту и маленькую белую точку "
            "на ней, если они видны.\n\n"
            "Опиши положение точки относительно карты.\n"
            "Не выдумывай координаты и не делай "
            "неподтверждённых выводов."
        )

        content = [
            {
                "type": "text",
                "text": user_prompt
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": image_url
                }
            }
        ]

        answer = await ask_ai(
            user_id,
            content
        )

        await status_message.edit_text(
            "🗺️ Анализ Momo Vision:\n\n" + answer
        )

    except Exception as error:

        print(
            f"Vision API error: {type(error).__name__}: {error}"
        )

        await status_message.edit_text(
            "⚠️ Не удалось проанализировать изображение.\n\n"
            "Возможные причины:\n"
            "• Модель не поддерживает изображения.\n"
            "• API временно недоступен.\n"
            "• Ошибка при обработке скриншота.\n\n"
            "Подробности можно посмотреть в логах Render."
        )


# ==========================================
# ОБЫЧНЫЕ СООБЩЕНИЯ
# ==========================================

@dp.message(F.text)
async def ai_message(message: Message):

    user_id = message.from_user.id
    user_text = message.text.strip()

    if not user_text:
        return

    try:

        answer = await ask_ai(
            user_id,
            user_text
        )

        await send_long_message(
            message,
            answer
        )

    except Exception as error:

        print(
            f"AI API error: {type(error).__name__}: {error}"
        )

        await message.answer(
            "⚠️ Не удалось получить ответ от ИИ.\n"
            "Попробуй немного позже."
        )


# ==========================================
# FASTAPI LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    global bot
    global client
    global polling_task

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    api_key = os.getenv("OPENAI_API_KEY")

    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN не задан в Render"
        )

    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY не задан в Render"
        )

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=BASE_URL
    )

    bot = Bot(token=token)

    polling_task = asyncio.create_task(
        dp.start_polling(bot)
    )

    print("Momo AI Partner 2.0 запущен!")
    print(f"Модель: {MODEL}")
    print(f"API: {BASE_URL}")

    try:

        yield

    finally:

        if polling_task:

            polling_task.cancel()

            try:
                await polling_task

            except asyncio.CancelledError:
                pass

            except Exception as error:
                print(f"Polling shutdown error: {error}")

        if bot:
            await bot.session.close()

        if client:
            await client.close()

        print("Momo AI Partner остановлен.")


# ==========================================
# FASTAPI
# ==========================================

app = FastAPI(
    title="Momo AI Partner 2.0",
    version="2.0.1",
    lifespan=lifespan
)


@app.get("/")
async def home():

    return {
        "status": "online",
        "name": "Momo AI Partner 2.0",
        "version": "2.0.1",
        "model": MODEL,
        "vision": "enabled"
    }


@app.get("/health")
async def health():

    return {
        "status": "ok"
    }


# ==========================================
# START SERVER
# ==========================================

if __name__ == "__main__":

    import uvicorn

    port = int(
        os.environ.get("PORT", 10000)
    )

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port
    )
