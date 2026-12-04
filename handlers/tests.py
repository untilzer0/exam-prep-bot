"""Тесты с адаптивной сложностью (FSM)."""
from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.db import Database
from content import catalog
from content.loader import store
from services.adaptive import adjust_difficulty, difficulty_label
from .common import check_usage, limit_message, back_to_menu_kb

router = Router()

QUESTIONS_PER_TEST = 5
LETTERS = ["A", "B", "C", "D"]


class TestState(StatesGroup):
    answering = State()


def _question_kb(idx: int) -> object:
    b = InlineKeyboardBuilder()
    for i in range(4):
        b.button(text=LETTERS[i], callback_data=f"ans:{i}")
    b.adjust(4)
    return b.as_markup()


async def _start_test(cq: CallbackQuery, db: Database, state: FSMContext):
    user = await db.get_user(cq.from_user.id)
    if not user or not user.get("selected_exam") or not user.get("selected_subject"):
        await cq.message.edit_text("⚠️ Сначала выбери экзамен и предмет.")
        await cq.answer()
        return

    exam_id = user["selected_exam"]
    subj_id = user["selected_subject"]

    allowed, used, limit = await check_usage(db, cq.from_user.id, "tests")
    if not allowed:
        await cq.message.edit_text(
            limit_message("tests", used, limit),
            reply_markup=back_to_menu_kb([("💎 Подписка", "sub")]),
        )
        await cq.answer()
        return

    difficulty = await db.get_difficulty(cq.from_user.id, exam_id, subj_id)
    questions = store.pick_questions(exam_id, subj_id, difficulty, QUESTIONS_PER_TEST)
    if len(questions) < 3:
        await cq.message.edit_text(
            "😕 Вопросов для этого предмета пока мало. Попробуй другой предмет.",
            reply_markup=back_to_menu_kb(),
        )
        await cq.answer()
        return

    await db.increment_usage(cq.from_user.id, "tests")

    await state.update_data(
        exam_id=exam_id, subj_id=subj_id, questions=questions,
        idx=0, correct=0, difficulty=difficulty,
    )
    await state.set_state(TestState.answering)
    await _show_question(cq, state)


async def _show_question(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    questions = data["questions"]
    idx = data["idx"]
    q = questions[idx]
    subj_name = catalog.subject_name(data["exam_id"], data["subj_id"])
    text = (
        f"📝 <b>Тест — {subj_name}</b>\n"
        f"Вопрос {idx + 1}/{len(questions)} · Сложность {difficulty_label(q.get('difficulty', 1))}\n\n"
        f"<b>{q['text']}</b>\n\n"
        + "\n".join(f"{LETTERS[i]}. {o}" for i, o in enumerate(q["options"]))
    )
    await cq.message.edit_text(text, reply_markup=_question_kb(idx))
    await cq.answer()


@router.callback_query(F.data == "test:start")
async def start_test(cq: CallbackQuery, db: Database, state: FSMContext):
    await state.clear()
    await _start_test(cq, db, state)


@router.callback_query(TestState.answering, F.data.startswith("ans:"))
async def handle_answer(cq: CallbackQuery, db: Database, state: FSMContext):
    data = await state.get_data()
    if not data.get("questions"):
        await cq.answer("Тест не найден, начни заново", show_alert=True)
        return

    choice = int(cq.data.split(":", 1)[1])
    questions = data["questions"]
    idx = data["idx"]
    q = questions[idx]
    correct_index = q["correct_index"]
    is_correct = choice == correct_index
    correct = data["correct"] + (1 if is_correct else 0)

    await state.update_data(correct=correct)

    result = "✅ <b>Верно!</b>" if is_correct else f"❌ <b>Неверно.</b> Правильный ответ: {LETTERS[correct_index]}"
    expl = q.get("explanation", "")
    text = (
        f"{result}\n\n"
        f"<b>{q['text']}</b>\n\n"
        + ("\n".join(f"{LETTERS[i]}. {o}" for i, o in enumerate(q["options"]))) + "\n\n"
        + (f"💡 <b>Пояснение:</b> {expl}" if expl else "")
    )

    idx += 1
    await state.update_data(idx=idx)

    if idx >= len(questions):
        b = InlineKeyboardBuilder()
        b.button(text="⬅️ В меню", callback_data="menu")
        b.adjust(1)
        await cq.message.edit_text(text, reply_markup=b.as_markup())
        await cq.answer()
        await _finish(cq, db, state)
    else:
        b = InlineKeyboardBuilder()
        b.button(text="➡️ Дальше", callback_data="test:next")
        b.adjust(1)
        await cq.message.edit_text(text, reply_markup=b.as_markup())
        await cq.answer()


@router.callback_query(TestState.answering, F.data == "test:next")
async def next_question(cq: CallbackQuery, state: FSMContext):
    await _show_question(cq, state)


async def _finish(cq: CallbackQuery, db: Database, state: FSMContext):
    data = await state.get_data()
    exam_id = data["exam_id"]
    subj_id = data["subj_id"]
    total = len(data["questions"])
    correct = data["correct"]
    old_diff = data["difficulty"]
    new_diff = adjust_difficulty(old_diff, correct, total)

    await db.set_difficulty(cq.from_user.id, exam_id, subj_id, new_diff)
    await db.record_test_result(cq.from_user.id, exam_id, subj_id, correct, total)

    pct = round(correct / total * 100) if total else 0
    verdict = "🏆 Отлично!" if pct >= 85 else ("👍 Хорошо" if pct >= 60 else "💪 Потренируйся ещё")
    diff_note = ""
    if new_diff > old_diff:
        diff_note = f"\n\n📈 Сложность повышена: {difficulty_label(old_diff)} → {difficulty_label(new_diff)}"
    elif new_diff < old_diff:
        diff_note = f"\n\n📉 Сложность снижена: {difficulty_label(old_diff)} → {difficulty_label(new_diff)}"

    subj_name = catalog.subject_name(exam_id, subj_id)
    text = (
        f"📊 <b>Результат теста</b>\n"
        f"Предмет: {subj_name}\n\n"
        f"✅ Верно: <b>{correct}/{total}</b> ({pct}%)\n"
        f"{verdict}{diff_note}"
    )
    b = InlineKeyboardBuilder()
    b.button(text="📝 Ещё тест", callback_data="test:start")
    b.button(text="📚 К урокам", callback_data="lessons")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    await cq.message.answer(text, reply_markup=b.as_markup())
    await state.clear()
