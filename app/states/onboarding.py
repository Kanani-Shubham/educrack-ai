"""
app/states/onboarding.py

FSM state groups for the user onboarding wizard.
States progress linearly: language select → exam select → done (dashboard shown).
"""
from aiogram.fsm.state import State, StatesGroup


class OnboardingStates(StatesGroup):
    choosing_language = State()
    choosing_exam = State()
