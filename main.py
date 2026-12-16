
import os
import asyncio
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

SYSTEM_PROMPT = """
Ты — Momo AI Partner, умный ИИ-напарник.
Твоя модель — GPT-6 Luna.
Общайся на русском языке.
Будь дружелюбным, сообразительным и кратким.
Понимай обычные сообщения пользователя.
Помогай анализировать игровые ситуации.
Не утверждай, что управляешь игрой,
если игровой модуль ещё не подключён.
"""

histories = {}
MAX_HISTORY = 10


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "🤖 Привет! Я Momo AI Partner!\n\n"
        "🧠 GPT-6 Luna подключается через XeroSharc.\n"
        "Напиши /help для списка команд."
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
        "Просто напиши мне сообщение,\n"
        "и я отвечу с помощью ИИ!"
    )


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        "🧠 API XeroSharc настроен.\n"
        f"Модель: {MODEL}\n"
        "🎮 Игровой модуль пока не подключён."
    )


@dp.message(Command("ping"))
async def ping(message: Message):
    await message.answer("🏓 Pong! Momo на связи!")


@dp.message(Command("reset"))
async def reset(message: Message):
    histories.pop(message.from_user.id, None)
    await message.answer("🧹 Память диалога очищена!")


@dp.message(F.text)
async def ai_message(message: Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    if not user_text:
        return

    history = histories.setdefault(user_id, [])
    history.append({
        "role": "user",
        "content": user_text
    })

    try:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                *history
            ],
            max_tokens=500
        )

        answer = response.choices[0].message.content

        if not answer:
            answer = "Не получилось сформировать ответ."

        history.append({
            "role": "assistant",
            "content": answer
        })

        histories[user_id] = history[-MAX_HISTORY:]

        for i in range(0, len(answer), 4000):
            await message.answer(answer[i:i + 4000])

    except Exception as error:
        print(f"XeroSharc API error: {error}")

        if history and history[-1]["role"] == "user":
            history.pop()

        await message.answer(
            "⚠️ Не удалось получить ответ от ИИ.\n"
            "Проверь API и попробуй позже."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot, polling_task, client

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    api_key = os.getenv("OPENAI_API_KEY")

    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан")

    if not api_key:
        raise RuntimeError("OPENAI_API_KEY не задан")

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
    title="Momo AI Partner",
    lifespan=lifespan
)


@app.get("/")
async def home():
    return {
        "status": "online",
        "name": "Momo AI Partner",
        "model": MODEL
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port
    )
