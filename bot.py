import asyncio
import logging
import random
from aiogram import Bot, Dispatcher, Router
from aiogram.types import Message, CallbackQuery, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.filters import CommandStart
from aiogram.utils.keyboard import ReplyKeyboardBuilder

# --- Налаштування ---
BOT_TOKEN = "8465000572:AAFL_u2a6oLG5F3uE9k6dOh6lSsRva_2EjI"

# Логи українською
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()

# --- Стани ---
class GameStates(StatesGroup):
    bot_guessing = State()   # Бот вгадує
    user_guessing = State()  # Користувач вгадує

# --- Рекорди ---
records = {
    "guess_human": {"attempts": float("inf"), "username": "Немає"},
    "guess_bot": {"attempts": float("inf"), "username": "Немає"}
}

# --- Клавіатури ---
def get_start_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text="🤖 Бот вгадує моє число"))
    builder.add(KeyboardButton(text="👤 Я вгадую число бота"))
    builder.add(KeyboardButton(text="🏆 Переглянути рекорди"))
    return builder.as_markup(resize_keyboard=True)

def get_feedback_keyboard(guess):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬆️ Вище", callback_data=f"higher_{guess}")],
        [InlineKeyboardButton(text="⬇️ Нижче", callback_data=f"lower_{guess}")],
        [InlineKeyboardButton(text="✅ Вгадав", callback_data=f"correct_{guess}")]
    ])

# --- Команда /start ---
@router.message(CommandStart())
async def start_command(message: Message):
    logger.info(f"Користувач @{message.from_user.username} почав гру")
    await message.answer("🎮 Обери режим гри:", reply_markup=get_start_keyboard())

# --- Вибір режиму ---
@router.message(lambda m: m.text in ["🤖 Бот вгадує моє число", "👤 Я вгадую число бота", "🏆 Переглянути рекорди"])
async def handle_mode(message: Message, state: FSMContext):
    username = message.from_user.username or message.from_user.first_name

    if message.text == "🏆 Переглянути рекорди":
        record_human = f"🤖 Бот вгадав за {records['guess_human']['attempts']} спроб. 🏅 @{records['guess_human']['username']}"
        record_bot = f"👤 Ви вгадали за {records['guess_bot']['attempts']} спроб. 🏅 @{records['guess_bot']['username']}"
        await message.answer(f"{record_human}\n{record_bot}")
        return

    if message.text == "🤖 Бот вгадує моє число":
        logger.info(f"Режим: Бот вгадує число користувача (@{username})")
        await state.set_state(GameStates.bot_guessing)
        await state.update_data(min_val=1, max_val=100, attempts=0)
        await make_bot_guess(message, state)

    elif message.text == "👤 Я вгадую число бота":
        number = random.randint(1, 100)
        logger.info(f"Режим: Користувач @{username} вгадує число {number}")
        await state.set_state(GameStates.user_guessing)
        await state.update_data(number=number, attempts=0)
        await message.answer("🔢 Я загадав число від 1 до 100. Спробуй вгадати!")

# --- Логіка: бот вгадує ---
async def make_bot_guess(message_or_callback, state: FSMContext):
    data = await state.get_data()
    min_val = data["min_val"]
    max_val = data["max_val"]
    attempts = data["attempts"] + 1

    guess = random.randint(min_val, max_val)
    await state.update_data(attempts=attempts)

    logger.info(f"Спроба №{attempts}: бот припустив число {guess}")

    text = f"🤔 Спроба #{attempts}: {guess}\n📌 Натисни кнопку:"
    if isinstance(message_or_callback, Message):
        await message_or_callback.answer(text, reply_markup=get_feedback_keyboard(guess))
    else:
        await message_or_callback.message.edit_text(text, reply_markup=get_feedback_keyboard(guess))

@router.callback_query(lambda c: c.data.startswith(("higher_", "lower_", "correct_")), GameStates.bot_guessing)
async def process_feedback(callback: CallbackQuery, state: FSMContext):
    username = callback.from_user.username or callback.from_user.first_name
    data = await state.get_data()
    action, guess_str = callback.data.split("_")
    guess = int(guess_str)

    min_val = data["min_val"]
    max_val = data["max_val"]

    if action == "higher":
        min_val = guess + 1
        logger.info(f"Відповідь користувача: Число більше {guess}")
    elif action == "lower":
        max_val = guess - 1
        logger.info(f"Відповідь користувача: Число менше {guess}")
    elif action == "correct":
        attempts = data["attempts"]
        await callback.message.edit_text(f"🎉 Я вгадав ваше число {guess} за {attempts} спроб!")
        if attempts < records["guess_human"]["attempts"]:
            records["guess_human"] = {"attempts": attempts, "username": username}
            logger.info(f"🏆 Новий рекорд: бот вгадав за {attempts} спроб (@{username})")
        await state.clear()
        return

    if min_val > max_val:
        await callback.message.edit_text("⚠️ Схоже, ви мене заплутали 😅 Почніть нову гру через /start")
        logger.warning(f"Діапазон вийшов за межі — гра завершена")
        await state.clear()
        return

    await state.update_data(min_val=min_val, max_val=max_val)
    await make_bot_guess(callback, state)

# --- Логіка: користувач вгадує ---
@router.message(lambda m: m.text.isdigit(), GameStates.user_guessing)
async def process_user_guess(message: Message, state: FSMContext):
    username = message.from_user.username or message.from_user.first_name
    data = await state.get_data()
    number = data["number"]
    attempts = data["attempts"] + 1
    await state.update_data(attempts=attempts)

    guess = int(message.text)
    logger.info(f"Спроба №{attempts}: користувач @{username} ввів {guess}")

    if guess == number:
        await message.answer(f"🎉 Ви вгадали число {number} за {attempts} спроб!")
        if attempts < records["guess_bot"]["attempts"]:
            records["guess_bot"] = {"attempts": attempts, "username": username}
            logger.info(f"🏆 Новий рекорд: користувач @{username} вгадав за {attempts} спроб")
        await state.clear()
    elif guess < number:
        await message.answer("⬆️ Моє число більше!")
    else:
        await message.answer("⬇️ Моє число менше!")

# --- Некоректний ввід ---
@router.message()
async def invalid_input(message: Message):
    await message.answer("⚠️ Будь ласка, оберіть режим через /start або введіть число.")

# --- Запуск ---
dp.include_router(router)

async def main():
    logger.info("🚀 Бот запущений та чекає на команди...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
