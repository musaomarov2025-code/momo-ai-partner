
import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

bot = None
dp = Dispatcher()
polling_task = None


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "🤖 Momo AI Partner подключён!\n\n"
        "Команда /status — проверить состояние сервера."
    )


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram-бот подключён.\n"
        "🎮 Игровой модуль пока не подключён."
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
