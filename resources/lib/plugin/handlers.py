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


class PluginHandlers(
    ArtworkHandlers,
    MetadataHandlers,
    ProgressHandlers,
    LabelHandlers,
    WidgetHandlers,
    CreditHandlers,
    MusicHandlers,
    BaseHandlers,
):
    """High-level plugin actions (artwork, metadata, typewriter) with focus guarding."""
