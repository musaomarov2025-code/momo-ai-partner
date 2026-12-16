
import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

bot = None
dp = Dispatcher()
polling_task = None


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "🤖 Привет! Я Momo AI Partner.\n\n"
        "Я готов принимать твои команды!\n"
        "Напиши /help, чтобы увидеть список команд."
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "📋 Команды Momo:\n\n"
        "/start — запустить бота\n"
        "/help — список команд\n"
        "/status — состояние сервера\n"
        "/ping — проверить связь"
    )


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        "🎮 Игровой модуль пока не подключён."
    )


@dp.message(Command("ping"))
async def ping(message: Message):
    await message.answer("🏓 Pong! Momo на связи!")


@dp.message(F.text)
async def text_message(message: Message):
    await message.answer(
        "📩 Я получил твоё сообщение!\n"
        "Игровые команды пока не подключены."
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot, polling_task

    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан")

    bot = Bot(token=token)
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


app = FastAPI(title="Momo AI Partner", lifespan=lifespan)


@app.get("/")
async def home():
    return {
        "status": "online",
        "name": "Momo AI Partner",
        "message": "Server is running!"
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
