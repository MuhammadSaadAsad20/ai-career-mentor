from app.models import Difficulty, Level


def determine_level(experience: int) -> Level:
    if experience <= 1:
        return Level.BEGINNER
    if experience <= 4:
        return Level.INTERMEDIATE
    return Level.ADVANCED


def suggest_difficulty(level: Level) -> Difficulty:
    return {
        Level.BEGINNER: Difficulty.BASIC,
        Level.INTERMEDIATE: Difficulty.MEDIUM,
        Level.ADVANCED: Difficulty.HARD,
    }[level]
