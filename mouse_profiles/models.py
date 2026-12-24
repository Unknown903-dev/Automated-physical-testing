"""Shared data types for saved mouse profiles."""

from typing import Any, TypedDict


Profile = dict[str, Any]


class ClickData(TypedDict, total=False):
    x: float
    y: float
    time: float
    button: str
