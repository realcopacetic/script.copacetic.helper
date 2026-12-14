"""
Patches for the plugin handlers' area modules (plugin/areas/): a name patched in every
area that imports it, as one patch on plugin/handlers.py covered them all before.
Import after install_stubs.
"""

from contextlib import ExitStack, contextmanager
from unittest import mock

from resources.lib.shared import utilities
from resources.lib.plugin.areas import (
    artwork,
    base,
    credits,
    labels,
    metadata,
    music,
    progress,
    widgets,
)

AREAS = (artwork, base, credits, labels, metadata, music, progress, widgets)


def area_patches(name, new):
    """
    (module, name, new) for each area module holding name, for a test's patch loop.
    """
    return [(module, name, new) for module in AREAS if name in vars(module)]


def label_reads(label):
    """
    The real get_infolabels with label (a path to its value) answering its reads, to
    patch where a module reads an item's labels; utilities' other readers stay real.
    """

    def read(target, keys):
        with mock.patch.object(utilities, "infolabel", label):
            return utilities.get_infolabels(target, keys)

    return read


@contextmanager
def patch_areas(**names):
    """
    Patch each name in every area module that holds it, for the with block.
    """
    with ExitStack() as stack:
        for name, new in names.items():
            for target in area_patches(name, new):
                stack.enter_context(mock.patch.object(*target))
        yield
