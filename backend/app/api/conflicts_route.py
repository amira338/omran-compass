"""The differences between the guides over the whole library (rules/register.py). No input, nothing stored."""
from fastapi import APIRouter

from app.rules.register import register

router = APIRouter()


@router.get("/conflicts")
def conflicts() -> dict:
    return register()
