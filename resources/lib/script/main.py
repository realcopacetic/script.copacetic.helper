# author: realcopacetic

"""
Parses a RunScript call and runs the action it names from the registry script.py
passes in.
"""

import sys
from typing import Callable

from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_params


class Main:
    """Entry point for scripts. Parses argv, dispatches actions via REGISTRY."""

    def __init__(self, registry: dict[str, Callable]) -> None:
        self._registry = registry
        self.params = self._parse_argv()
        action = self.params.pop("action", "").strip()
        if not action:
            log.debug("No 'action' provided; aborting.")
            return

        if (fn := self._dispatch(action)) is None:
            log.warning(f"Unknown action: {action}")
            return

        kwargs = {k: v for k, v in self.params.items() if not k.startswith("_")}
        try:
            fn(**kwargs)
            log.debug(f"Script ran action '{action}' with params: {kwargs}")
        except Exception:
            log.exception(f"Action '{action}' raised with params {kwargs}")

    def _parse_argv(self) -> dict[str, str]:
        """
        The parser accepts both plugin-style querystrings and RunScript k=v tokens,
        preserves literal '+', tolerates raw '&' and commas in values, and %-decodes.
        """
        return parse_params(sys.argv, mode="script")

    def _dispatch(self, action: str) -> Callable | None:
        """
        Resolve an action name to a callable from the provided registry.

        :param action: Action name to look up.
        :return: Registered callable, or None if not found.
        """
        return self._registry.get(action)
