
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


bot = None
dp = Dispatcher()
polling_task = None
client = None

MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    "https://xerosharc.site/v1"
)

MAX_HISTORY = 10
MAX_IMAGE_SIZE = 8 * 1024 * 1024

SYSTEM_PROMPT = """
Ты — Momo AI Partner 2.0.
Общайся на русском языке.
Ты игровой напарник пользователя в MooMoo.io.

Твои задачи:
- анализировать игровые ситуации;
- распознавать интерфейс игры;
- находить мини-карту;
- искать белую точку игрока на мини-карте;
- описывать примерное положение точки;
- анализировать ресурсы и обстановку;
- помогать планировать развитие и защиту.

При анализе изображения:
1. Найди мини-карту, если она видна.
2. Попробуй найти белую точку игрока.
3. Опиши её положение относительно мини-карты.
4. Если точка не видна, честно сообщи об этом.
5. Не выдумывай координаты и игровые данные.

Помни:
Ты пока только анализируешь присланные скриншоты.
Не утверждай, что самостоятельно управляешь персонажем.
Отвечай понятно, дружелюбно и по делу.
"""

histories = {}


async def ask_ai(user_id, content):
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
        max_tokens=700
    )

    answer = response.choices[0].message.content

    if not answer:
        answer = "Не получилось сформировать ответ."

    history.append({
        "role": "user",
        "content": (
            content if isinstance(content, str)
            else "Пользователь отправил игровой скриншот."
        )
    })

    history.append({
        "role": "assistant",
        "content": answer
    })

    histories[user_id] = history[-MAX_HISTORY:]

    return answer


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "🤖 Привет! Я Momo AI Partner 2.0!\n\n"
        "🧠 ИИ-помощник подключён.\n"
        "👁️ Теперь я могу анализировать игровые скриншоты, "
        "если модель поддерживает изображения.\n\n"
        "Отправь скриншот MooMoo.io для анализа.\n"
        "/help — список команд."
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "📋 Команды Momo:\n\n"
        "/start — запуск\n"
        "/help — помощь\n"
        "/status — состояние\n"
        "/ping — проверка связи\n"
        "/reset — очистить память\n\n"
        "📸 Отправь фотографию игрового экрана, "
        "и я попробую найти мини-карту и твою точку."
    )


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        f"🧠 Модель: {MODEL}\n"
        "👁️ Анализ изображений: проверяется при отправке фото.\n"
        "🎮 Автоматическое управление персонажем пока не подключено."
    )


@dp.message(Command("ping"))
async def ping(message: Message):
    await message.answer("🏓 Pong! Momo на связи!")


@dp.message(Command("reset"))
async def reset(message: Message):
    histories.pop(message.from_user.id, None)
    await message.answer("🧹 Память диалога очищена!")


@dp.message(F.photo)
async def analyze_photo(message: Message):
    user_id = message.from_user.id
    photo = message.photo[-1]

    if photo.file_size and photo.file_size > MAX_IMAGE_SIZE:
        await message.answer(
            "⚠️ Изображение слишком большое. "
            "Отправь скриншот меньшего размера."
        )
        return

    status_message = await message.answer(
        "👁️ Momo изучает игровой экран..."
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

        prompt = message.caption or (
            "Проанализируй этот скриншот MooMoo.io. "
            "Найди мини-карту и белую точку игрока. "
            "Опиши их расположение."
        )

        content = [
            {
                "type": "text",
                "text": prompt
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": image_url
                }
            }
        ]

        answer = await ask_ai(user_id, content)

        await status_message.edit_text(
            "🗺️ **Анализ Momo Vision:**\n\n" + answer,
            parse_mode="Markdown"
        )

    except Exception as error:
        print(f"Vision API error: {error}")

        await status_message.edit_text(
            "⚠️ Не удалось проанализировать изображение.\n\n"
            "Возможно, выбранная модель или API "
            "не поддерживает обработку картинок.\n"
            "Подробности смотри в логах Render."
        )


@dp.message(F.text)
async def ai_message(message: Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    if not user_text:
        return

    try:
        answer = await ask_ai(user_id, user_text)

        for i in range(0, len(answer), 4000):
            await message.answer(answer[i:i + 4000])

    except Exception as error:
        print(f"AI API error: {error}")

        await message.answer(
            "⚠️ Не удалось получить ответ от ИИ. "
            "Попробуй позже."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot, polling_task, client

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    api_key = os.getenv("OPENAI_API_KEY")

    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN не задан"
        )

    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY не задан"
        )

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=BASE_URL
    )

    bot = Bot(token=token)

    polling_task = asyncio.create_task(
        dp.start_polling(bot)
    )

    try:
        yield

    finally:
        if polling_task:
            polling_task.cancel()

            try:
                await polling_task
            except asyncio.CancelledError:
                pass

        await bot.session.close()
        await client.close()


app = FastAPI(
    title="Momo AI Partner 2.0",
    lifespan=lifespan
)


@app.get("/")
async def home():
    return {
        "status": "online",
        "name": "Momo AI Partner 2.0",
        "model": MODEL
    }


@app.get("/health")
async def health():
    return {
        "status": "ok"
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 10000))

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port
    )
