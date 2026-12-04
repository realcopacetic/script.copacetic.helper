# author: realcopacetic

"""
The plugin's info handlers: PluginHandlers, one method per info= request, built from
the area classes in plugin/areas/ and looked up by registry.py for plugin.py and for
the service's served lists.
"""

from resources.lib.plugin.areas.artwork import ArtworkHandlers
from resources.lib.plugin.areas.base import BaseHandlers
from resources.lib.plugin.areas.credits import CreditHandlers
from resources.lib.plugin.areas.labels import LabelHandlers
from resources.lib.plugin.areas.metadata import MetadataHandlers
from resources.lib.plugin.areas.music import MusicHandlers
from resources.lib.plugin.areas.progress import ProgressHandlers
from resources.lib.plugin.areas.widgets import WidgetHandlers
from resources.lib.plugin.registry import PluginInfoRegistry

_AREAS = (
    BaseHandlers,
    ArtworkHandlers,
    MetadataHandlers,
    ProgressHandlers,
    LabelHandlers,
    WidgetHandlers,
    CreditHandlers,
    MusicHandlers,
)

# One flat class body, not subclasses: the registry collects only the class's own
# namespace, so every area's methods are copied into it.
PluginHandlers = PluginInfoRegistry(
    "PluginHandlers",
    (),
    {
        "__module__": __name__,
        "__doc__": "High-level plugin actions (artwork, metadata, typewriter) with "
        "focus guarding.",
        **{
            name: member
            for area in _AREAS
            for name, member in vars(area).items()
            if not name.startswith("__") or name == "__init__"
        },
    },
)
