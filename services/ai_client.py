"""Клиент ИИ-помощника (DeepSeek / OpenRouter, OpenAI-совместимый API)."""
import json
import re
import httpx
import config


SYSTEM_PROMPT = (
    "Ты — дружелюбный репетитор-помощник внутри Telegram-бота подготовки к экзаменам "
    "(IELTS, ОГЭ, ЕГЭ, ПДД). Твоя задача — понятно объяснять темы, разбирать ошибки, "
    "приводить примеры и мотивировать ученика. Отвечай на русском языке (кроме случаев, "
    "когда речь идёт об английском для IELTS — тогда можно приводить примеры на английском). "
    "Будь кратким и структурированным, используй списки. Если вопрос вне учебной тематики, "
    "мягко верни разговор к подготовке к экзаменам."
)


def _extract_json(text: str) -> dict:
    """Достать первый JSON-объект из ответа ИИ (убирает markdown-ограждения)."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("JSON not found in AI reply")
    return json.loads(text[start:end + 1])


class AIClient:
    def __init__(self):
        self.api_key = config.AI_API_KEY
        self.base_url = config.AI_BASE_URL.rstrip("/")
        self.model = config.AI_MODEL

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    async def chat(self, messages: list[dict], max_tokens: int = 900) -> str:
        """messages: [{'role': 'user'/'assistant', 'content': '...'}]"""
        url = self.base_url + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
            "max_tokens": max_tokens,
            "temperature": 0.6,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                raise RuntimeError(f"AI API error {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    async def explain_topic(self, exam_name: str, subject: str, topic: str) -> str:
        msgs = [
            {
                "role": "user",
                "content": (
                    f"Объясни понятно тему «{topic}» по предмету «{subject}» "
                    f"для подготовки к {exam_name}. Дай структурированный разбор, "
                    f"ключевые правила/формулы и 1-2 примера."
                ),
            }
        ]
        return await self.chat(msgs)

    async def explain_answer(self, question: str, options: list[str],
                             correct: str, user_choice: str) -> str:
        msgs = [
            {
                "role": "user",
                "content": (
                    f"Ученик ответил на вопрос: «{question}»\n"
                    f"Варианты: {options}\n"
                    f"Правильный ответ: {correct}\n"
                    f"Ученик выбрал: {user_choice}\n"
                    "Объясни, почему правильный ответ именно такой, и почему выбранный "
                    "учеником вариант (если неверный) — ошибочен. Кратко и по делу."
                ),
            }
        ]
        return await self.chat(msgs)

    async def answer_free(self, question: str) -> str:
        return await self.chat([{"role": "user", "content": question}])

    async def generate_questions(self, exam_name: str, subject_name: str,
                                 difficulty: int, count: int = 5,
                                 topics: list[str] | None = None) -> list[dict]:
        """Сгенерировать тестовые вопросы ИИ под уровень знаний ученика."""
        topic_str = ", ".join(topics) if topics else "по всему курсу"
        level_hint = {
            1: "базовые определения и самые простые понятия",
            2: "простые базовые задания",
            3: "задания среднего уровня",
            4: "достаточно сложные задания",
            5: "продвинутые и сложные задания",
        }.get(difficulty, "задания среднего уровня")

        prompt = (
            f"Ты — составитель заданий для подготовки к экзамену {exam_name}.\n"
            f"Предмет: «{subject_name}». Темы: {topic_str}.\n"
            f"Уровень знаний ученика: {difficulty}/5 ({level_hint}).\n\n"
            f"Сгенерируй ровно {count} вопросов, которые точно соответствуют этому уровню.\n"
            f"Требования: ровно 4 варианта ответа, ровно один правильный, "
            f"и краткое объяснение правильного ответа.\n\n"
            f"Верни СТРОГО ТОЛЬКО валидный JSON (без markdown и пояснений):\n"
            f'{{"questions":[{{"text":"...","options":["...","...","...","..."],'
            f'"correct_index":0,"explanation":"..."}}]}}'
        )
        reply = await self.chat([{"role": "user", "content": prompt}], max_tokens=1600)
        data = _extract_json(reply)
        return data.get("questions", [])


ai_client = AIClient()
