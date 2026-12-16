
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
# CONFIGURATION
# ==========================================

MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")

BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    "https://xerosharc.site/v1"
)

MAX_HISTORY = 12
MAX_IMAGE_SIZE = 8 * 1024 * 1024
MESSAGE_LIMIT = 4000

bot = None
client = None
dp = Dispatcher()
polling_task = None

histories = {}

# Последний скриншот каждого пользователя
previous_images = {}


# ==========================================
# MOMO PERSONALITY
# ==========================================

SYSTEM_PROMPT = """
Ты — Momo AI Partner 2.1.
Ты игровой ИИ-напарник пользователя в MooMoo.io.

Общайся на русском языке.
Будь дружелюбным, внимательным и полезным.
Отвечай понятно и по делу.

ТВОИ ЗАДАЧИ:

1. Анализировать игровые скриншоты.
2. Распознавать интерфейс MooMoo.io.
3. Находить мини-карту.
4. Находить белую точку игрока.
5. Сравнивать два скриншота.
6. Определять примерное направление движения.
7. Анализировать игровые объекты и окружение.
8. Помогать с тактикой, ресурсами и защитой.

МИНИ-КАРТА:

На мобильных скриншотах MooMoo.io
в первую очередь проверяй верхний левый угол.

Там может находиться квадратная мини-карта.

Ищи маленькую белую точку.
Она может обозначать положение игрока.

Не путай мини-карту с панелью ресурсов,
кнопками и другими элементами интерфейса.

АНАЛИЗ ДВУХ СКРИНШОТОВ:

Если пользователь отправил два изображения,
первое изображение — ПРЕДЫДУЩЕЕ,
второе изображение — ТЕКУЩЕЕ.

Сравнивай именно эти изображения.

Порядок действий:

1. Найди мини-карту на первом изображении.
2. Найди мини-карту на втором изображении.
3. Определи положение белой точки на обоих.
4. Сравни её положение относительно границ карты.
5. Определи предполагаемое направление движения.
6. Сообщи, насколько уверен в результате.

Возможные направления:
- вверх;
- вниз;
- влево;
- вправо;
- вверх-влево;
- вверх-вправо;
- вниз-влево;
- вниз-вправо;
- положение практически не изменилось.

ВАЖНЫЕ ОГРАНИЧЕНИЯ:

Не сравнивай точки, если мини-карты на изображениях
не удалось надёжно сопоставить.

Не путай движение камеры, изменение масштаба
и движение самой точки.

Если точка неразличима, сообщи об этом.

Не выдумывай координаты и направления.

ФОРМАТ ОТВЕТА ПРИ СРАВНЕНИИ:

🗺️ Сравнение мини-карт

Предыдущая позиция:
...

Текущая позиция:
...

Направление:
...

Уверенность:
...

Комментарий:
...

Если получено только одно изображение,
выполни обычный анализ без сравнения.

ПОМНИ:

Ты анализируешь только присланные изображения.
Ты не видишь экран в реальном времени.
Ты не управляешь персонажем самостоятельно.

Честность и точность важнее уверенного,
но неподтверждённого ответа.
"""


# ==========================================
# AI REQUEST
# ==========================================

async def ask_ai(user_id, content):

    if client is None:
        raise RuntimeError("AI-клиент не запущен")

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
        max_tokens=1000
    )

    answer = response.choices[0].message.content

    if not answer:
        answer = "Не получилось сформировать ответ."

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
# LONG MESSAGES
# ==========================================

async def send_long_message(message, text):

    if not text:
        text = "Пустой ответ от ИИ."

    for i in range(0, len(text), MESSAGE_LIMIT):

        await message.answer(
            text[i:i + MESSAGE_LIMIT]
        )


# ==========================================
# START
# ==========================================

@dp.message(Command("start"))
async def start(message: Message):

    await message.answer(
        "🤖 Привет! Я Momo AI Partner 2.1!\n\n"
        "🧠 Игровой ИИ-напарник подключён.\n"
        "👁️ Momo Vision готов к анализу.\n"
        "🗺️ Теперь я могу сравнивать два скриншота "
        "и искать изменение положения игрока.\n\n"
        "📸 Отправь первый скриншот, затем второй.\n\n"
        "/help — список команд."
    )


# ==========================================
# HELP
# ==========================================

@dp.message(Command("help"))
async def help_command(message: Message):

    await message.answer(
        "📋 КОМАНДЫ MOMO:\n\n"
        "/start — запуск\n"
        "/help — помощь\n"
        "/status — состояние сервера\n"
        "/ping — проверка связи\n"
        "/reset — очистить память и скриншот\n\n"
        "📸 ОТПРАВЬ ДВА СКРИНШОТА:\n"
        "Первый — начальное положение.\n"
        "Второй — новое положение.\n"
        "Я попробую определить направление движения."
    )


# ==========================================
# STATUS
# ==========================================

@dp.message(Command("status"))
async def status(message: Message):

    user_id = message.from_user.id

    has_previous = user_id in previous_images

    await message.answer(
        "🟢 Сервер работает.\n"
        "🤖 Telegram подключён.\n"
        f"🧠 Модель: {MODEL}\n"
        "👁️ Momo Vision: включён.\n"
        f"🖼️ Предыдущий скриншот: "
        f"{'сохранён' if has_previous else 'отсутствует'}\n"
        "🎮 Автоматическое управление не подключено."
    )


# ==========================================
# PING
# ==========================================

@dp.message(Command("ping"))
async def ping(message: Message):

    await message.answer(
        "🏓 Pong! Momo на связи!"
    )


# ==========================================
# RESET
# ==========================================

@dp.message(Command("reset"))
async def reset(message: Message):

    user_id = message.from_user.id

    histories.pop(user_id, None)
    previous_images.pop(user_id, None)

    await message.answer(
        "🧹 Память очищена!\n"
        "Предыдущий скриншот удалён.\n"
        "Можешь начать новое сравнение."
    )


# ==========================================
# VISION IMAGE HELPERS
# ==========================================

def make_image_content(label, image_url):

    return [
        {
            "type": "text",
            "text": label
        },
        {
            "type": "image_url",
            "image_url": {
                "url": image_url
            }
        }
    ]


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

        current_image = (
            "data:image/jpeg;base64,"
            + encoded_image
        )

        old_image = previous_images.get(user_id)

        if old_image:

            await status_message.edit_text(
                "🔍 Momo Vision сравнивает два скриншота..."
            )

            content = []

            content.extend(
                make_image_content(
                    "ИЗОБРАЖЕНИЕ 1 — ПРЕДЫДУЩИЙ СКРИНШОТ. "
                    "Используй его как начальную позицию игрока.",
                    old_image
                )
            )

            content.extend(
                make_image_content(
                    "ИЗОБРАЖЕНИЕ 2 — ТЕКУЩИЙ СКРИНШОТ. "
                    "Используй его как новую позицию игрока.",
                    current_image
                )
            )

            prompt = message.caption or (
                "Сравни два скриншота MooMoo.io.\n"
                "Найди мини-карты в верхнем левом углу.\n"
                "Сравни положение белой точки игрока.\n"
                "Определи предполагаемое направление движения.\n"
                "Не выдумывай данные."
            )

            content.insert(
                0,
                {
                    "type": "text",
                    "text": prompt
                }
            )

        else:

            content = [
                {
                    "type": "text",
                    "text": message.caption or (
                        "Это первый скриншот MooMoo.io.\n"
                        "Найди мини-карту в верхнем левом углу.\n"
                        "Найди белую точку игрока.\n"
                        "Опиши её примерное положение.\n"
                        "Этот скриншот станет начальной точкой "
                        "для следующего сравнения."
                    )
                }
            ]

            content.extend(
                make_image_content(
                    "ТЕКУЩИЙ СКРИНШОТ.",
                    current_image
                )
            )

        answer = await ask_ai(
            user_id,
            content
        )

        # Сохраняем новый скриншот только после
        # успешного ответа API.
        previous_images[user_id] = current_image

        if old_image:

            header = "🗺️ СРАВНЕНИЕ MOMO VISION 2.1\n\n"

        else:

            header = (
                "🗺️ MOMO VISION 2.1\n\n"
                "Первый скриншот сохранён. "
                "Следующий будет сравниваться с ним.\n\n"
            )

        await status_message.edit_text(
            header + answer
        )

    except Exception as error:

        print(
            f"Vision API error: "
            f"{type(error).__name__}: {error}"
        )

        await status_message.edit_text(
            "⚠️ Не удалось проанализировать скриншот.\n\n"
            "Возможно, модель не поддерживает изображения "
            "или API временно недоступен.\n\n"
            "Подробности смотри в логах Render."
        )


# ==========================================
# TEXT MESSAGES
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
            f"AI API error: "
            f"{type(error).__name__}: {error}"
        )

        await message.answer(
            "⚠️ Не удалось получить ответ от ИИ.\n"
            "Попробуй позже."
        )


# ==========================================
# SERVER LIFESPAN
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

    print("Momo AI Partner 2.1 запущен!")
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

                print(
                    f"Polling shutdown error: {error}"
                )

        if bot:

            await bot.session.close()

        if client:

            await client.close()

        previous_images.clear()
        histories.clear()

        print("Momo AI Partner остановлен.")


# ==========================================
# FASTAPI
# ==========================================

app = FastAPI(
    title="Momo AI Partner 2.1",
    version="2.1.0",
    lifespan=lifespan
)


@app.get("/")
async def home():

    return {
        "status": "online",
        "name": "Momo AI Partner 2.1",
        "version": "2.1.0",
        "model": MODEL,
        "vision": True,
        "image_comparison": True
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
