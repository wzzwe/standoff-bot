import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9006194307:AAGN0Lf7dgNpqJM7SCcKSpd-CGsYpFVi9cQ"
STARS_PER_GOLD = 0.5
MIN_GOLD = 100
STEP_GOLD = 50
GIFT_RECIPIENT = "@goldaadmin"
SUPPORT_CONTACT = "@goldaadmin"

PROXY_URL = None

logging.basicConfig(level=logging.INFO)

if PROXY_URL:
    from aiogram.client.session.aiohttp import AiohttpSession
    bot = Bot(token=BOT_TOKEN, session=AiohttpSession(proxy=PROXY_URL))
else:
    bot = Bot(token=BOT_TOKEN)

dp = Dispatcher()


# --- СОСТОЯНИЯ (FSM) ---
class BuyStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_standoff_id = State()
    waiting_for_screenshot = State()


# --- ВСПОМОГАТЕЛЬНЫЕ ---
def decompose_stars(stars: int) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    remaining = stars
    for size in (100, 50, 25):
        count = remaining // size
        if count > 0:
            result.append((size, count))
            remaining -= count * size
    return result


# --- КЛАВИАТУРЫ ---
def main_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Купить голду", callback_data="buy_gold")
    builder.button(text="🆘 Поддержка", callback_data="support")
    builder.adjust(2)
    return builder.as_markup()


def cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="cancel")
    return builder.as_markup()


# --- ХЭНДЛЕРЫ ---
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Здравствуйте! Это бот для обмена звезд на голду с минимальной комиссией.",
        reply_markup=main_menu_kb(),
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_kb())


@dp.callback_query(F.data == "buy_gold")
async def process_buy_gold(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await state.set_state(BuyStates.waiting_for_amount)

    await callback.message.edit_text(
        "Курс: 1 голда — 0,5 звезд.\n"
        "Пример: 100 звезд ≈ 200 голды.\n\n"
        "⚠️ Подарки в Telegram можно отправлять только номиналом <b>25</b>, "
        "<b>50</b> и <b>100</b> звезд — бот сам подскажет, сколько и каких подарков отправить.\n\n"
        "Введите количество голды, кратное 50 или 100:",
        parse_mode="HTML",
        reply_markup=cancel_kb(),
    )


@dp.callback_query(F.data == "support")
async def process_support(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        f"🆘 Поддержка\n\n"
        f"По любым вопросам пишите: {SUPPORT_CONTACT}",
        parse_mode="HTML",
    )


@dp.message(BuyStates.waiting_for_amount)
async def process_amount(message: Message, state: FSMContext):
    text = (message.text or "").strip()

    if not text.isdigit():
        await message.answer(
            "Пожалуйста, введите количество голды числом, кратное 50 или 100.",
            reply_markup=cancel_kb(),
        )
        return

    gold_amount = int(text)

    if gold_amount < MIN_GOLD:
        await message.answer(
            f"❌ Минимальное количество — <b>{MIN_GOLD} голды</b>.\n"
            f"Вы ввели {gold_amount}. Попробуйте снова:",
            parse_mode="HTML",
            reply_markup=cancel_kb(),
        )
        return

    if gold_amount % STEP_GOLD != 0:
        await message.answer(
            f"❌ Количество должно быть кратно <b>{STEP_GOLD}</b> "
            f"(50, 100, 150, 200, 250…).\n"
            f"Вы ввели {gold_amount}. Попробуйте снова:",
            parse_mode="HTML",
            reply_markup=cancel_kb(),
        )
        return

    await state.update_data(gold_amount=gold_amount)
    await state.set_state(BuyStates.waiting_for_standoff_id)

    await message.answer(
        f"Вы выбрали <b>{gold_amount} голды</b>.\n\n"
        "Пожалуйста, укажите ваш <b>ID в Standoff 2</b>, "
        "чтобы мы знали, на какой аккаунт зачислить голду:",
        parse_mode="HTML",
        reply_markup=cancel_kb(),
    )


@dp.message(BuyStates.waiting_for_standoff_id)
async def process_standoff_id(message: Message, state: FSMContext):
    standoff_id = (message.text or "").strip()

    if len(standoff_id) < 3 or not standoff_id.isdigit():
        await message.answer(
            "Пожалуйста, введите корректный <b>ID в Standoff 2</b> "
            "(только цифры, минимум 3 символа).\n\n"
            "Найти его можно в профиле игры.",
            parse_mode="HTML",
            reply_markup=cancel_kb(),
        )
        return

    data = await state.get_data()
    gold_amount = data.get("gold_amount", 0)
    await state.update_data(standoff_id=standoff_id)
    await state.set_state(BuyStates.waiting_for_screenshot)

    stars_amount = int(gold_amount * STARS_PER_GOLD)
    breakdown = decompose_stars(stars_amount)
    breakdown_lines = "\n".join(
        f"• <b>{count}</b> × подарок на <b>{size}</b> ⭐"
        for size, count in breakdown
    )

    await message.answer(
        f"Вы выбрали <b>{gold_amount} голды</b>.\n\n"
        f"Ваш ID в Standoff 2: <b>{standoff_id}</b>\n"
        f"⭐ Всего нужно: <b>{stars_amount} звезд</b>\n\n"
        "⚠️ В Telegram подарки можно отправлять только по <b>25</b>, <b>50</b> и <b>100</b> звезд.\n"
        "Отправьте следующие подарки:\n"
        f"{breakdown_lines}\n\n"
        f"На этот аккаунт: {GIFT_RECIPIENT}\n\n"
        "📸 После отправки подарков <b>пришлите снимок экрана</b> (скриншот) сюда.",
        parse_mode="HTML",
        reply_markup=cancel_kb(),
    )


@dp.message(BuyStates.waiting_for_screenshot, F.photo)
async def process_screenshot(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "✅ Скриншот получен. Ожидаем подтверждения оплаты.",
        reply_markup=main_menu_kb(),
    )


@dp.message(BuyStates.waiting_for_screenshot)
async def process_wrong_screenshot(message: Message, state: FSMContext):
    await message.answer(
        "📸 Пожалуйста, пришлите <b>снимок экрана</b> (фото) с отправленными подарками.",
        parse_mode="HTML",
        reply_markup=cancel_kb(),
    )


@dp.callback_query(F.data == "cancel")
async def process_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Отменено")
    await callback.message.edit_text(
        "Действие отменено. Выберите действие:",
        reply_markup=main_menu_kb(),
    )


# --- ЗАПУСК ---
async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())