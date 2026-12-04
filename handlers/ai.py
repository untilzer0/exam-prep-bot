"""ИИ-помощник на DeepSeek."""
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.db import Database
from content import catalog
from services.ai_client import ai_client
from .common import check_usage, limit_message, back_to_menu_kb

router = Router()


class AIState(StatesGroup):
    chatting = State()
    explain_wrong = State()


def _ai_menu_kb() -> object:
    b = InlineKeyboardBuilder()
    b.button(text="❓ Задать вопрос", callback_data="ai:ask")
    b.button(text="📖 Объяснить тему урока", callback_data="ai:topic")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "ai")
async def ai_menu(cq: CallbackQuery, db: Database, state: FSMContext):
    await state.clear()
    sub = await db.get_subscription(cq.from_user.id)
    note = "💎 Подписка — безлимит сообщений." if db.is_subscribed(sub) else \
        f"🎁 Бесплатно до {config_free_ai()} сообщений в день."
    await cq.message.edit_text(
        "🤖 <b>ИИ-помощник</b>\n\n"
        "Я на базе DeepSeek. Могу:\n"
        "• объяснить любую тему\n"
        "• разобрать ошибку в тесте\n"
        "• ответить на вопрос\n\n" + note,
        reply_markup=_ai_menu_kb(),
    )
    await cq.answer()


def config_free_ai() -> int:
    import config
    return config.FREE_DAILY_AI_MESSAGES


async def _check_ai(db: Database, user_id: int) -> tuple[bool, int, int | None]:
    return await check_usage(db, user_id, "ai_messages")


async def _run_ai(cq_or_msg, db: Database, state: FSMContext, prompt: str):
    user_id = cq_or_msg.from_user.id
    allowed, used, limit = await _check_ai(db, user_id)
    if not allowed:
        txt = limit_message("ai_messages", used, limit)
        kb = back_to_menu_kb([("💎 Подписка", "sub")])
        await cq_or_msg.answer(txt, reply_markup=kb)
        return

    await db.increment_usage(user_id, "ai_messages")
    await cq_or_msg.answer("🤖 Думаю…")
    try:
        answer = await ai_client.answer_free(prompt)
        await cq_or_msg.answer(answer, reply_markup=back_to_menu_kb())
    except Exception as e:
        await cq_or_msg.answer(
            "⚠️ Не удалось получить ответ от ИИ. Попробуй позже.\n"
            f"({e})",
            reply_markup=back_to_menu_kb(),
        )


@router.callback_query(F.data == "ai:ask")
async def ai_ask(cq: CallbackQuery, state: FSMContext):
    await state.set_state(AIState.chatting)
    await cq.message.answer(
        "Напиши свой вопрос — я объясню. ✍️\n"
        "(например: «объясни закон Ома» или «в чём разница между Present Perfect и Past Simple?»)"
    )
    await cq.answer()


@router.callback_query(F.data == "ai:topic")
async def ai_topic(cq: CallbackQuery, db: Database, state: FSMContext):
    await state.set_state(AIState.chatting)
    user = await db.get_user(cq.from_user.id)
    if user and user.get("selected_subject"):
        subj = catalog.subject_name(user["selected_exam"], user["selected_subject"])
        await cq.message.answer(
            f"Напиши, какую тему по предмету <b>{subj}</b> объяснить. 📖"
        )
    else:
        await cq.message.answer("Напиши, какую тему объяснить. 📖")
    await cq.answer()


@router.message(AIState.chatting)
async def ai_answer(message: Message, db: Database, state: FSMContext):
    await _run_ai(message, db, state, message.text)
    await state.clear()
