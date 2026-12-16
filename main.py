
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
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

# История отдельно для каждого пользователя
histories = {}
MAX_HISTORY = 10

SYSTEM_PROMPT = """
Ты — Momo AI Partner, дружелюбный ИИ-напарник.
Общайся на русском языке.
Отвечай понятно, кратко и по делу.
Помогай пользователю анализировать игровые ситуации.
Не утверждай, что игровой модуль подключён, если это не так.
"""


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "🤖 Привет! Я Momo AI Partner.\n"
        "Теперь у меня есть искусственный интеллект!\n\n"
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
        "/reset — очистить память диалога\n\n"
        "Или просто напиши мне сообщение!"
    )


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        "🧠 OpenAI API подключён.\n"
        "🎮 Игровой модуль пока не подключён."
    )


@dp.message(Command("ping"))
async def ping(message: Message):
    await message.answer("🏓 Momo на связи!")


@dp.message(Command("reset"))
async def reset(message: Message):
    histories.pop(message.from_user.id, None)
    await message.answer("🧹 История нашего диалога очищена!")


@dp.message(F.text)
async def ai_message(message: Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    if not user_text:
        return

    history = histories.setdefault(user_id, [])
    history.append({"role": "user", "content": user_text})

    try:
        response = await client.responses.create(
            model=MODEL,
            instructions=SYSTEM_PROMPT,
            input=history,
            max_output_tokens=500
        )

        answer = response.output_text

        if not answer:
            answer = "Не получилось сформировать ответ. Попробуй ещё раз."

        history.append({"role": "assistant", "content": answer})

        # Храним не больше 10 сообщений
        histories[user_id] = history[-MAX_HISTORY:]

        # Telegram ограничивает длину сообщения
        for i in range(0, len(answer), 4000):
            await message.answer(answer[i:i + 4000])

    except Exception as error:
        print(f"OpenAI error: {error}")

        # Удаляем неотвеченный запрос из истории
        if history and history[-1]["role"] == "user":
            history.pop()

        await message.answer(
            "⚠️ Не удалось получить ответ от ИИ. "
            "Попробуй немного позже."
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

    bot = Bot(token=token)
    client = AsyncOpenAI(api_key=api_key)

    polling_task = asyncio.create_task(dp.start_polling(bot))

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


app = FastAPI(title="Momo AI Partner", lifespan=lifespan)


@app.get("/")
async def home():
    return {
        "status": "online",
        "name": "Momo AI Partner",
        "ai": "enabled"
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
