"""Provider connectors loaded by backend name, independently of the trial runner."""

from collections.abc import Callable
from importlib import import_module
from typing import TYPE_CHECKING, cast

from pydantic_ai.models import AbstractModel

if TYPE_CHECKING:
    from ..model import ModelConfig


def load_connector(backend: str) -> Callable[["ModelConfig", str | None], AbstractModel]:
    """Load an installed connector; never fall back to a different provider."""
    module_name = f"{__name__}.{backend.replace('-', '_')}"
    try:
        module = import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name != module_name:
            raise
        raise ValueError(f"Unknown model backend: {backend}") from error
    return cast(Callable[["ModelConfig", str | None], AbstractModel], module.build_model)
