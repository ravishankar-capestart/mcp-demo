"""All eight strategies, in demo order."""

from agent.modes.base import BreakIt, Card, Mode, RunEnv
from agent.modes.baseline import Baseline
from agent.modes.caching import Caching
from agent.modes.codemode import CodeMode
from agent.modes.compact import Compact
from agent.modes.composite import Composite
from agent.modes.routing import Routing
from agent.modes.scope import Scope
from agent.modes.search import Search

MODES: list[Mode] = [Baseline(), Scope(), Search(), Routing(), Caching(), Compact(), Composite(), CodeMode()]

__all__ = ["MODES", "BreakIt", "Card", "Mode", "RunEnv"]
