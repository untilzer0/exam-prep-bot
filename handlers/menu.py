"""Главное меню и навигация."""
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext

from database.db import Database
from content import catalog
from .common import main_menu_kb, subject_menu_kb

router = Router()


@router.callback_query(F.data == "menu")
@router.message(Command("menu"))
async def show_menu(event, db: Database, state: FSMContext):
    """Работает и для CallbackQuery, и для Message (через /menu)."""
    await state.clear()
    user = await db.get_user(event.from_user.id)
    text = "🏠 <b>Главное меню</b>"
    if user and user.get("selected_exam") and user.get("selected_subject"):
        exam_id = user["selected_exam"]
        subj_id = user["selected_subject"]
        exam_meta = catalog.EXAMS.get(exam_id, {})
        subj_name = catalog.subject_name(exam_id, subj_id)
        text += (
            f"\n\nЭкзамен: {exam_meta.get('emoji', '')} <b>{exam_meta.get('name', exam_id)}</b>"
            f"\nПредмет: <b>{subj_name}</b>"
        )
    else:
        text += "\n\n⚠️ Сначала выбери экзамен и предмет."

    if isinstance(event, Message):
        await event.answer(text, reply_markup=main_menu_kb())
    else:
        await event.message.edit_text(text, reply_markup=main_menu_kb())
        await event.answer()


@router.callback_query(F.data == "settings")
async def settings_menu(cq: CallbackQuery, db: Database):
    user = await db.get_user(cq.from_user.id)
    exam_id = user.get("selected_exam") if user else None
    subj_id = user.get("selected_subject") if user else None

    lines = ["⚙️ <b>Настройки</b>\n"]
    if exam_id:
        exam_meta = catalog.EXAMS.get(exam_id, {})
        lines.append(f"Экзамен: {exam_meta.get('emoji','')} <b>{exam_meta.get('name', exam_id)}</b>")
    if subj_id:
        lines.append(f"Предмет: <b>{catalog.subject_name(exam_id, subj_id)}</b>")

    lines.append("\nВыбери действие:")
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="🔄 Сменить экзамен", callback_data="change_exam")
    if exam_id:
        b.button(text="📌 Сменить предмет", callback_data=f"pick_subject:{exam_id}")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    await cq.message.edit_text("\n".join(lines), reply_markup=b.as_markup())
    await cq.answer()


@router.callback_query(F.data.startswith("pick_subject:"))
async def pick_subject_from_settings(cq: CallbackQuery):
    exam_id = cq.data.split(":", 1)[1]
    meta = catalog.EXAMS[exam_id]
    await cq.message.edit_text(
        f"{meta['emoji']} <b>{meta['name']}</b>\nВыбери предмет:",
        reply_markup=subject_menu_kb(exam_id),
    )
    await cq.answer()
