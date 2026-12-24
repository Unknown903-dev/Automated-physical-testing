"""Shared data types for saved mouse profiles."""

from typing import Any, TypedDict


Profile = dict[str, Any]


class ClickData(TypedDict, total=False):
    x: float
    y: float
    time: float
    button: str
    action: str
    end_x: float
    end_y: float
    duration: float
