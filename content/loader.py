"""Загрузчик контента: уроки и вопросы из JSON-файлов.

Формат одного JSON-файла (на предмет/секцию):
{
  "exam_id": "oge",
  "subject_id": "math",
  "subject_name": "Математика",
  "topics": [
    {
      "id": "algebra",
      "name": "Алгебра",
      "lessons": [
        {"id": "alg-1", "title": "Линейные уравнения", "difficulty": 1, "content": "..."}
      ],
      "questions": [
        {"id": "q1", "difficulty": 1, "text": "...",
         "options": ["A", "B", "C", "D"], "correct_index": 0, "explanation": "..."}
      ]
    }
  ]
}
"""
import json
import os
import glob
import random
import config


class ContentStore:
    def __init__(self):
        self._subjects = {}  # (exam_id, subject_id) -> loaded dict
        self._load_all()

    def _load_all(self):
        pattern = os.path.join(config.CONTENT_DIR, "**", "*.json")
        files = [f for f in glob.glob(pattern, recursive=True)
                 if not os.path.basename(f).startswith("_")]
        for f in files:
            try:
                with open(f, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                exam = data.get("exam_id")
                subject = data.get("subject_id")
                if exam and subject:
                    self._subjects[(exam, subject)] = data
            except Exception as e:
                print(f"[content] Не удалось загрузить {f}: {e}")

    def has_subject(self, exam_id: str, subject_id: str) -> bool:
        return (exam_id, subject_id) in self._subjects

    def get_subject(self, exam_id: str, subject_id: str):
        return self._subjects.get((exam_id, subject_id))

    def get_topics(self, exam_id: str, subject_id: str) -> list:
        d = self.get_subject(exam_id, subject_id)
        return d["topics"] if d else []

    def get_lessons(self, exam_id: str, subject_id: str) -> list:
        """Все уроки предмета (с topic_id и topic_name)."""
        out = []
        for t in self.get_topics(exam_id, subject_id):
            for l in t.get("lessons", []):
                out.append({**l, "topic_id": t["id"], "topic_name": t["name"]})
        return out

    def get_questions(self, exam_id: str, subject_id: str) -> list:
        """Все вопросы предмета (с topic_id и topic_name)."""
        out = []
        for t in self.get_topics(exam_id, subject_id):
            for q in t.get("questions", []):
                out.append({**q, "topic_id": t["id"], "topic_name": t["name"]})
        return out

    def pick_questions(self, exam_id: str, subject_id: str, difficulty: int,
                       count: int, exclude_ids: set | None = None) -> list:
        """Выбрать вопросы вокруг нужной сложности (сл. ±2), перемешать."""
        exclude_ids = exclude_ids or set()
        all_q = [
            q for q in self.get_questions(exam_id, subject_id)
            if q.get("id") not in exclude_ids
        ]
        if not all_q:
            return []
        # сортируем по близости к целевой сложности
        all_q.sort(key=lambda q: abs(q.get("difficulty", 1) - difficulty))
        pool = all_q[: max(count * 4, count)]
        random.shuffle(pool)
        return pool[:count]

    def count_questions(self, exam_id: str, subject_id: str) -> int:
        return len(self.get_questions(exam_id, subject_id))

    def count_lessons(self, exam_id: str, subject_id: str) -> int:
        return len(self.get_lessons(exam_id, subject_id))


store = ContentStore()
