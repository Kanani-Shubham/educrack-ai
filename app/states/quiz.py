"""
app/states/quiz.py

FSM state groups for the Practice MCQ and Mock Test flows.
"""
from aiogram.fsm.state import State, StatesGroup


class QuizStates(StatesGroup):
    choosing_difficulty = State()
    choosing_topic = State()
    choosing_count = State()
    answering = State()
