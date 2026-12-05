"""Адаптивная сложность: пересчёт уровня по результату теста."""
import config


def adjust_difficulty(current: int, correct: int, total: int) -> int:
    """По результату теста повышаем/понижаем уровень сложности.

    - >= 85% верных -> +1
    - 60-84% -> без изменений
    - < 60% -> -1
    """
    if total == 0:
        return current
    ratio = correct / total
    if ratio >= 0.85:
        return min(config.MAX_DIFFICULTY, current + 1)
    if ratio < 0.60:
        return max(config.MIN_DIFFICULTY, current - 1)
    return current


def difficulty_label(d: int) -> str:
    return "⭐" * max(1, min(config.MAX_DIFFICULTY, d))


def level_from_xp(xp: int) -> int:
    """Уровень ученика по накопленному опыту."""
    return max(1, xp // 100 + 1)
