"""HTTP-бэкенд Mini App: aiohttp-сервер + REST API.

Раздаёт фронтенд из webapp/ и обслуживает JSON-API для всех экранов.
Авторизация — по заголовку X-Telegram-Init-Data (проверяется подпись).
"""
import json
import os
import time

from aiohttp import web

import config
from content import catalog
from content.loader import store
from services.adaptive import adjust_difficulty, difficulty_label, level_from_xp
from services.ai_client import ai_client
from services.telegram_auth import user_id_from
from database.db import Database

# in-memory сессии тестов: user_id -> dict
test_sessions: dict = {}

QUESTIONS_PER_TEST = 5
LETTERS = ["A", "B", "C", "D"]


# ---------- helpers ----------

def _uid(request: web.Request) -> int | None:
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    return user_id_from(init_data, config.BOT_TOKEN)


async def _require_user(request: web.Request, db: Database) -> tuple[int | None, dict | None]:
    uid = _uid(request)
    if not uid:
        return None, web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    user = await db.get_user(uid)
    if not user:
        user = await db.upsert_user(uid, "", "") or {}
        user = await db.get_user(uid)
    return uid, user


def _usage_payload(usage: dict, subscribed: bool) -> dict:
    return {
        "usage": {
            "lessons": usage.get("lessons", 0),
            "tests": usage.get("tests", 0),
            "ai_messages": usage.get("ai_messages", 0),
        },
        "limits": {
            "lessons": None if subscribed else config.FREE_DAILY_LESSONS,
            "tests": None if subscribed else config.FREE_DAILY_TESTS,
            "ai_messages": None if subscribed else config.FREE_DAILY_AI_MESSAGES,
        },
    }


# ---------- routes ----------

async def handle_index(request: web.Request):
    return web.FileResponse(os.path.join(config.WEBAPP_DIR, "index.html"))


async def handle_health(request: web.Request):
    return web.json_response({"ok": True, "status": "up"})


async def handle_static(request: web.Request):
    name = request.match_info["name"]
    if name not in ("app.js", "style.css"):
        raise web.HTTPNotFound()
    return web.FileResponse(os.path.join(config.WEBAPP_DIR, name))


async def api_init(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)

    await db.upsert_user(uid, "", "")
    user = await db.get_user(uid)
    sub = await db.get_subscription(uid)
    subscribed = db.is_subscribed(sub)
    usage = await db.usage_today(uid)

    exam_id = user.get("selected_exam")
    subject_id = user.get("selected_subject")
    difficulty = None
    if exam_id and subject_id:
        difficulty = await db.get_difficulty(uid, exam_id, subject_id)

    meta = await db.get_meta(uid)
    return web.json_response({
        "ok": True,
        "user": {"id": uid, "first_name": user.get("first_name")},
        "exam_id": exam_id,
        "subject_id": subject_id,
        "subscribed": subscribed,
        "sub_expires": sub.get("expires_at") if sub else None,
        "difficulty": difficulty,
        "xp": meta.get("xp", 0),
        "level": level_from_xp(meta.get("xp", 0)),
        "streak": meta.get("streak", 0),
        **_usage_payload(usage, subscribed),
        "exams": catalog.EXAMS,
        "plans": config.SUBSCRIPTION_PLANS,
    })


async def api_select_exam(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    body = await request.json()
    exam_id = body.get("exam_id")
    if exam_id not in catalog.EXAMS:
        return web.json_response({"ok": False, "error": "bad exam"}, status=400)
    await db.set_exam(uid, exam_id, "")
    return web.json_response({"ok": True, "subjects": catalog.get_subjects(exam_id)})


async def api_select_subject(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    body = await request.json()
    exam_id = body.get("exam_id")
    subject_id = body.get("subject_id")
    if exam_id not in catalog.EXAMS or subject_id not in catalog.get_subjects(exam_id):
        return web.json_response({"ok": False, "error": "bad subject"}, status=400)
    await db.set_exam(uid, exam_id, subject_id)
    return web.json_response({"ok": True})


async def api_lessons(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    user = await db.get_user(uid)
    exam_id = user.get("selected_exam")
    subject_id = user.get("selected_subject")
    if not exam_id or not subject_id:
        return web.json_response({"ok": False, "error": "no subject"}, status=400)
    done = await db.done_lesson_ids(uid, exam_id, subject_id)
    lessons = [
        {
            "id": l["id"], "title": l["title"], "topic_name": l.get("topic_name"),
            "difficulty": l.get("difficulty", 1), "done": l["id"] in done,
        }
        for l in store.get_lessons(exam_id, subject_id)
    ]
    return web.json_response({"ok": True, "lessons": lessons,
                              "subject_name": catalog.subject_name(exam_id, subject_id)})


async def api_lesson(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    user = await db.get_user(uid)
    exam_id = user.get("selected_exam")
    subject_id = user.get("selected_subject")
    body = await request.json()
    lesson_id = body.get("lesson_id")

    lessons = store.get_lessons(exam_id, subject_id)
    lesson = next((l for l in lessons if l["id"] == lesson_id), None)
    if not lesson:
        return web.json_response({"ok": False, "error": "not found"}, status=404)

    sub = await db.get_subscription(uid)
    subscribed = db.is_subscribed(sub)
    usage = await db.usage_today(uid)
    if not subscribed and usage.get("lessons", 0) >= config.FREE_DAILY_LESSONS:
        return web.json_response({"ok": False, "error": "limit", "field": "lessons",
                                  "used": usage.get("lessons", 0),
                                  "limit": config.FREE_DAILY_LESSONS}, status=429)

    await db.increment_usage(uid, "lessons")
    await db.mark_lesson_done(uid, exam_id, subject_id, lesson_id)
    await db.add_xp(uid, 10)
    return web.json_response({
        "ok": True,
        "lesson": {
            "id": lesson["id"], "title": lesson["title"],
            "topic_name": lesson.get("topic_name"),
            "difficulty": lesson.get("difficulty", 1),
            "content": lesson.get("content", ""),
        },
    })


async def api_test_start(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    user = await db.get_user(uid)
    exam_id = user.get("selected_exam")
    subject_id = user.get("selected_subject")
    if not exam_id or not subject_id:
        return web.json_response({"ok": False, "error": "no subject"}, status=400)

    sub = await db.get_subscription(uid)
    subscribed = db.is_subscribed(sub)
    usage = await db.usage_today(uid)
    if not subscribed and usage.get("tests", 0) >= config.FREE_DAILY_TESTS:
        return web.json_response({"ok": False, "error": "limit", "field": "tests",
                                  "used": usage.get("tests", 0),
                                  "limit": config.FREE_DAILY_TESTS}, status=429)

    difficulty = await db.get_difficulty(uid, exam_id, subject_id)

    questions = []
    ai_generated = False
    # 1) пробуем сгенерировать вопросы ИИ под уровень ученика
    try:
        exam_name = catalog.exam_name(exam_id)
        subject_name = catalog.subject_name(exam_id, subject_id)
        topics = [t["name"] for t in store.get_topics(exam_id, subject_id)]
        ai_qs = await ai_client.generate_questions(
            exam_name, subject_name, difficulty, QUESTIONS_PER_TEST, topics)
        questions = _normalize_ai_questions(ai_qs, difficulty)
        if len(questions) >= 3:
            ai_generated = True
        else:
            questions = []
    except Exception as e:
        print(f"[ai] генерация вопросов не удалась: {e}")

    # 2) фолбэк на готовые вопросы, если ИИ не сработал
    if not questions:
        questions = store.pick_questions(exam_id, subject_id, difficulty, QUESTIONS_PER_TEST)

    if len(questions) < 3:
        return web.json_response({"ok": False, "error": "no questions"}, status=400)

    await db.increment_usage(uid, "tests")
    test_sessions[uid] = {
        "exam_id": exam_id, "subject_id": subject_id, "questions": questions,
        "idx": 0, "correct": 0, "difficulty": difficulty,
    }
    q = questions[0]
    return web.json_response({
        "ok": True,
        "total": len(questions),
        "index": 0,
        "difficulty": difficulty,
        "ai_generated": ai_generated,
        "question": _strip_question(q),
    })


def _strip_question(q: dict) -> dict:
    return {"id": q["id"], "text": q["text"], "options": q["options"],
            "difficulty": q.get("difficulty", 1)}


def _normalize_ai_questions(ai_qs: list, difficulty: int) -> list[dict]:
    """Привести вопросы от ИИ к внутреннему формату, отбросив невалидные."""
    out = []
    for i, q in enumerate(ai_qs or []):
        if not isinstance(q, dict):
            continue
        options = q.get("options") or []
        ci = q.get("correct_index")
        text = str(q.get("text", "")).strip()
        if len(options) != 4 or not isinstance(ci, int) or not (0 <= ci < 4) or not text:
            continue
        out.append({
            "id": f"ai-{int(time.time())}-{i}",
            "text": text,
            "options": [str(o) for o in options],
            "correct_index": ci,
            "explanation": str(q.get("explanation", "")),
            "difficulty": difficulty,
        })
    return out


async def api_test_answer(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    session = test_sessions.get(uid)
    if not session:
        return web.json_response({"ok": False, "error": "no session"}, status=400)

    body = await request.json()
    choice = body.get("choice")
    questions = session["questions"]
    idx = session["idx"]
    q = questions[idx]

    if not isinstance(choice, int) or not (0 <= choice < len(q["options"])):
        return web.json_response({"ok": False, "error": "bad choice"}, status=400)

    is_correct = choice == q["correct_index"]
    session["correct"] += 1 if is_correct else 0
    session["idx"] += 1

    done = session["idx"] >= len(questions)
    result = {
        "ok": True,
        "is_correct": is_correct,
        "correct_index": q["correct_index"],
        "explanation": q.get("explanation", ""),
        "done": done,
    }

    if done:
        correct = session["correct"]
        total = len(questions)
        old_diff = session["difficulty"]
        new_diff = adjust_difficulty(old_diff, correct, total)
        await db.set_difficulty(uid, session["exam_id"], session["subject_id"], new_diff)
        await db.record_test_result(uid, session["exam_id"], session["subject_id"], correct, total)
        meta = await db.add_xp(uid, correct * 5)
        result["score"] = {
            "correct": correct, "total": total,
            "pct": round(correct / total * 100),
            "old_difficulty": old_diff, "new_difficulty": new_diff,
            "xp_gained": correct * 5,
            "xp": meta["xp"], "level": level_from_xp(meta["xp"]), "streak": meta["streak"],
        }
        test_sessions.pop(uid, None)
    else:
        result["next"] = _strip_question(questions[session["idx"]])
        result["index"] = session["idx"]
        result["total"] = len(questions)

    return web.json_response(result)


async def api_ai(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    body = await request.json()
    message = (body.get("message") or "").strip()
    if not message:
        return web.json_response({"ok": False, "error": "empty"}, status=400)

    sub = await db.get_subscription(uid)
    subscribed = db.is_subscribed(sub)
    usage = await db.usage_today(uid)
    if not subscribed and usage.get("ai_messages", 0) >= config.FREE_DAILY_AI_MESSAGES:
        return web.json_response({"ok": False, "error": "limit", "field": "ai_messages",
                                  "used": usage.get("ai_messages", 0),
                                  "limit": config.FREE_DAILY_AI_MESSAGES}, status=429)

    await db.increment_usage(uid, "ai_messages")
    try:
        reply = await ai_client.answer_free(message)
        return web.json_response({"ok": True, "reply": reply})
    except Exception as e:
        return web.json_response({"ok": False, "error": f"ai_failed: {e}"}, status=502)


async def api_progress(request: web.Request):
    db: Database = request.app["db"]
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    user = await db.get_user(uid)
    exam_id = request.query.get("exam_id") or user.get("selected_exam")
    subject_id = request.query.get("subject_id") or user.get("selected_subject")
    if not exam_id or not subject_id:
        return web.json_response({"ok": False, "error": "no subject"}, status=400)
    if exam_id not in catalog.EXAMS or subject_id not in catalog.get_subjects(exam_id):
        return web.json_response({"ok": False, "error": "bad subject"}, status=400)

    sub = await db.get_subscription(uid)
    difficulty = await db.get_difficulty(uid, exam_id, subject_id)
    stats = await db.get_test_stats(uid, exam_id, subject_id)
    done = await db.done_lesson_ids(uid, exam_id, subject_id)
    usage = await db.usage_today(uid)

    acc = round(stats["correct"] / stats["total_answered"] * 100) if stats["total_answered"] else 0
    meta = await db.get_meta(uid)
    return web.json_response({
        "ok": True,
        "exam_id": exam_id,
        "exam_name": catalog.exam_name(exam_id),
        "subject_id": subject_id,
        "subject_name": catalog.subject_name(exam_id, subject_id),
        "subscribed": db.is_subscribed(sub),
        "difficulty": difficulty,
        "lessons_done": len(done),
        "tests_taken": stats["tests_taken"],
        "accuracy": acc,
        "correct": stats["correct"],
        "total_answered": stats["total_answered"],
        "xp": meta.get("xp", 0),
        "level": level_from_xp(meta.get("xp", 0)),
        "streak": meta.get("streak", 0),
        "usage": usage,
    })


async def api_invoice(request: web.Request):
    """Создать ссылку на оплату Stars (инвойс) и вернуть её фронтенду."""
    uid = _uid(request)
    if not uid:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    body = await request.json()
    plan_id = body.get("plan_id")
    plan = config.get_plan(plan_id)
    if not plan:
        return web.json_response({"ok": False, "error": "bad plan"}, status=400)

    bot = request.app["bot"]
    from aiogram.types import LabeledPrice
    link = await bot.create_invoice_link(
        title=f"Подписка «{plan['title']}»",
        description=f"Безлимитный доступ на {plan['days']} дней.",
        payload=f"sub:{plan_id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"Подписка {plan['title']}", amount=plan["stars"])],
    )
    return web.json_response({"ok": True, "invoice_link": link})


# ---------- app builder ----------

def build_app(db: Database, bot) -> web.Application:
    app = web.Application(middlewares=[_cors_middleware])
    app["db"] = db
    app["bot"] = bot

    app.router.add_get("/", handle_index)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/{name:app\\.js|style\\.css}", handle_static)
    app.router.add_post("/api/init", api_init)
    app.router.add_post("/api/select_exam", api_select_exam)
    app.router.add_post("/api/select_subject", api_select_subject)
    app.router.add_get("/api/lessons", api_lessons)
    app.router.add_post("/api/lesson", api_lesson)
    app.router.add_post("/api/test/start", api_test_start)
    app.router.add_post("/api/test/answer", api_test_answer)
    app.router.add_post("/api/ai", api_ai)
    app.router.add_get("/api/progress", api_progress)
    app.router.add_post("/api/invoice", api_invoice)
    return app


@web.middleware
async def _cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.json_response({"ok": True}, headers=_cors_headers())
    resp = await handler(request)
    resp.headers.update(_cors_headers())
    return resp


def _cors_headers() -> dict:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    }
