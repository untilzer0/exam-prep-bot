"""Уроки: список и просмотр теории."""
from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.db import Database
from content import catalog
from content.loader import store
from .common import check_usage, limit_message, back_to_menu_kb

router = Router()


def _lessons_kb(exam_id: str, subject_id: str, done: set) -> object:
    lessons = store.get_lessons(exam_id, subject_id)
    b = InlineKeyboardBuilder()
    for i, l in enumerate(lessons, start=1):
        mark = "✅ " if l["id"] in done else ""
        b.button(text=f"{mark}{i}. {l['title']}",
                 callback_data=f"lesson:{exam_id}:{subject_id}:{l['id']}")
    b.adjust(1)
    b.button(text="📝 Пройти тест", callback_data="test:start")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "lessons")
async def lessons_list(cq: CallbackQuery, db: Database):
    user = await db.get_user(cq.from_user.id)
    if not user or not user.get("selected_exam") or not user.get("selected_subject"):
        await cq.message.edit_text("⚠️ Сначала выбери экзамен и предмет.")
        await cq.answer()
        return
    exam_id = user["selected_exam"]
    subj_id = user["selected_subject"]
    lessons = store.get_lessons(exam_id, subj_id)
    if not lessons:
        await cq.message.edit_text(
            "😕 Для этого предмета пока нет уроков. Попробуй другой предмет или тест.",
            reply_markup=back_to_menu_kb(),
        )
        await cq.answer()
        return
    done = await db.done_lesson_ids(cq.from_user.id, exam_id, subj_id)
    subj_name = catalog.subject_name(exam_id, subj_id)
    await cq.message.edit_text(
        f"📚 <b>Уроки — {subj_name}</b>\n\n"
        f"Выбери урок. Пройденные отмечены ✅.",
        reply_markup=_lessons_kb(exam_id, subj_id, done),
    )
    await cq.answer()


@router.callback_query(F.data.startswith("lesson:"))
async def show_lesson(cq: CallbackQuery, db: Database):
    _, exam_id, subject_id, lesson_id = cq.data.split(":", 3)
    lessons = store.get_lessons(exam_id, subject_id)
    lesson = next((l for l in lessons if l["id"] == lesson_id), None)
    if not lesson:
        await cq.answer("Урок не найден", show_alert=True)
        return

    allowed, used, limit = await check_usage(db, cq.from_user.id, "lessons")
    if not allowed:
        await cq.message.edit_text(
            limit_message("lessons", used, limit),
            reply_markup=back_to_menu_kb([("💎 Подписка", "sub")]),
        )
        await cq.answer()
        return

    await db.increment_usage(cq.from_user.id, "lessons")
    await db.mark_lesson_done(cq.from_user.id, exam_id, subject_id, lesson_id)

    content = lesson.get("content", "")
    text = (
        f"📚 <b>{lesson['title']}</b>\n"
        f"Тема: {lesson.get('topic_name', '')}\n"
        f"Сложность: {'⭐' * lesson.get('difficulty', 1)}\n\n"
        f"{content}\n\n"
        "✅ Урок пройден! Закрепи знания тестом."
    )
    b = InlineKeyboardBuilder()
    b.button(text="📝 Пройти тест", callback_data="test:start")
    b.button(text="📖 К списку уроков", callback_data="lessons")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)

    # длинные уроки шлём новым сообщением, иначе редактируем
    if len(text) > 3500:
        await cq.message.answer(text[:4000], reply_markup=b.as_markup())
        await cq.answer()
    else:
        await cq.message.edit_text(text, reply_markup=b.as_markup())
        await cq.answer()
