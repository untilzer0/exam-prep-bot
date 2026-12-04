"""Каталог экзаменов и предметов."""

# subject_id -> отображаемое имя (и эмодзи для меню)
EXAMS = {
    "ielts": {
        "name": "IELTS",
        "emoji": "🇬🇧",
        "desc": "Международный экзамен по английскому языку",
        "subjects": {
            "reading": "📖 Reading",
            "writing": "✍️ Writing",
            "listening": "🎧 Listening",
            "speaking": "🗣️ Speaking",
            "vocabulary": "🔤 Vocabulary",
            "grammar": "📚 Grammar",
        },
    },
    "oge": {
        "name": "ОГЭ",
        "emoji": "🎓",
        "desc": "Основной государственный экзамен (9 класс)",
        "subjects": {
            "math": "📐 Математика",
            "russian": "🇷🇺 Русский язык",
            "physics": "⚛️ Физика",
            "chemistry": "🧪 Химия",
            "biology": "🧬 Биология",
            "history": "🏛️ История",
            "social": "🤝 Обществознание",
            "geography": "🌍 География",
            "informatics": "💻 Информатика",
            "literature": "📜 Литература",
            "english": "🇬🇧 Английский язык",
        },
    },
    "ege": {
        "name": "ЕГЭ",
        "emoji": "🏛️",
        "desc": "Единый государственный экзамен (11 класс)",
        "subjects": {
            "math_base": "📐 Математика (база)",
            "math_prof": "📈 Математика (профиль)",
            "russian": "🇷🇺 Русский язык",
            "physics": "⚛️ Физика",
            "chemistry": "🧪 Химия",
            "biology": "🧬 Биология",
            "history": "🏛️ История",
            "social": "🤝 Обществознание",
            "geography": "🌍 География",
            "informatics": "💻 Информатика",
            "literature": "📜 Литература",
            "english": "🇬🇧 Английский язык",
        },
    },
    "pdd": {
        "name": "ПДД",
        "emoji": "🚗",
        "desc": "Правила дорожного движения",
        "subjects": {
            "general": "📋 Общие положения",
            "signs": "🚸 Дорожные знаки",
            "marking": "🛣️ Дорожная разметка",
            "signals": "🚦 Светофор и регулировщик",
            "maneuvers": "↩️ Скорость и маневрирование",
            "intersections": "🔀 Проезд перекрёстков",
            "firstaid": "⛑️ Первая помощь",
            "responsibility": "⚖️ Ответственность",
        },
    },
}


def exam_name(exam_id: str) -> str:
    return EXAMS.get(exam_id, {}).get("name", exam_id)


def subject_name(exam_id: str, subject_id: str) -> str:
    return EXAMS.get(exam_id, {}).get("subjects", {}).get(subject_id, subject_id)


def get_subjects(exam_id: str) -> dict:
    return EXAMS.get(exam_id, {}).get("subjects", {})
