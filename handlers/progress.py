"""Прогресс пользователя."""
import time
from aiogram import Router, F
from aiogram.types import CallbackQuery

from database.db import Database
from content import catalog
from services.adaptive import difficulty_label
from .common import back_to_menu_kb

router = Router()


@router.callback_query(F.data == "progress")
async def show_progress(cq: CallbackQuery, db: Database):
    user = await db.get_user(cq.from_user.id)
    if not user or not user.get("selected_exam") or not user.get("selected_subject"):
        await cq.message.edit_text("⚠️ Сначала выбери экзамен и предмет.",
                                   reply_markup=back_to_menu_kb())
        await cq.answer()
        return
    exam_id = user["selected_exam"]
    subj_id = user["selected_subject"]

    sub = await db.get_subscription(cq.from_user.id)
    difficulty = await db.get_difficulty(cq.from_user.id, exam_id, subj_id)
    stats = await db.get_test_stats(cq.from_user.id, exam_id, subj_id)
    done = await db.done_lesson_ids(cq.from_user.id, exam_id, subj_id)
    usage = await db.usage_today(cq.from_user.id)

    subj_name = catalog.subject_name(exam_id, subj_id)
    sub_text = "💎 Подписка активна" if db.is_subscribed(sub) else "🎁 Бесплатный тариф"

    acc = round(stats["correct"] / stats["total_answered"] * 100) if stats["total_answered"] else 0

    text = (
        f"📊 <b>Твой прогресс</b>\n"
        f"Предмет: {subj_name}\n"
        f"Статус: {sub_text}\n\n"
        f"🎯 Уровень сложности: <b>{difficulty_label(difficulty)}</b> ({difficulty}/5)\n"
        f"✅ Пройдено уроков: <b>{len(done)}</b>\n"
        f"📝 Тестов решено: <b>{stats['tests_taken']}</b>\n"
        f"🎯 Точность ответов: <b>{acc}%</b> ({stats['correct']}/{stats['total_answered']})\n\n"
        f"Сегодня использовано:\n"
        f"• Уроки: {usage.get('lessons', 0)}\n"
        f"• Тесты: {usage.get('tests', 0)}\n"
        f"• Сообщения ИИ: {usage.get('ai_messages', 0)}"
    )
    await cq.message.edit_text(text, reply_markup=back_to_menu_kb())
    await cq.answer()
