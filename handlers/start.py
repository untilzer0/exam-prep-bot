"""Старт, выбор экзамена и предмета."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext

from database.db import Database
from content import catalog
from .common import exam_menu_kb, subject_menu_kb, main_menu_kb

router = Router()


def _greeting(name: str) -> str:
    return (
        f"Привет, {name}! 👋\n\n"
        "Я — твой персональный помощник для подготовки к экзаменам. "
        "Помогаю с <b>IELTS</b>, <b>ОГЭ</b>, <b>ЕГЭ</b> и <b>ПДД</b>.\n\n"
        "Внутри:\n"
        "📚 <b>Уроки</b> с теорией\n"
        "📝 <b>Тесты</b> с адаптивной сложностью\n"
        "🤖 <b>ИИ-помощник</b>, который объяснит любую тему\n\n"
        "🎁 <b>Бесплатный тариф</b>: 3 урока и 3 теста в день + ИИ.\n"
        "💎 <b>Подписка</b>: безлимит всего.\n\n"
        "С какого экзамена начнём?"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, state: FSMContext):
    await state.clear()
    await db.upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    await message.answer(_greeting(message.from_user.first_name or "друг"),
                         reply_markup=exam_menu_kb())


@router.callback_query(F.data == "change_exam")
async def change_exam(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await cq.message.edit_text("Выбери экзамен:", reply_markup=exam_menu_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("exam:"))
async def pick_exam(cq: CallbackQuery, db: Database):
    exam_id = cq.data.split(":", 1)[1]
    await db.set_exam(cq.from_user.id, exam_id, "")
    meta = catalog.EXAMS[exam_id]
    await cq.message.edit_text(
        f"{meta['emoji']} <b>{meta['name']}</b> — {meta['desc']}\n\n"
        "Выбери предмет или раздел, который хочешь изучать:",
        reply_markup=subject_menu_kb(exam_id),
    )
    await cq.answer()


@router.callback_query(F.data.startswith("subject:"))
async def pick_subject(cq: CallbackQuery, db: Database):
    _, exam_id, subject_id = cq.data.split(":", 2)
    await db.set_exam(cq.from_user.id, exam_id, subject_id)
    name = catalog.subject_name(exam_id, subject_id)
    exam_meta = catalog.EXAMS[exam_id]
    await cq.message.edit_text(
        f"✅ Выбран экзамен: {exam_meta['emoji']} <b>{exam_meta['name']}</b>\n"
        f"📌 Предмет: <b>{name}</b>\n\n"
        "Что делаем дальше?",
        reply_markup=main_menu_kb(),
    )
    await cq.answer()
