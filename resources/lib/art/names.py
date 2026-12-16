# author: realcopacetic

"""
The art types an artwork serve handles and their URL params, with no imports, so the
plugin entry reads them without loading art/opts.py.
"""

ART_TYPES = ("clearlogo", "background", "icon")
ART_URLS = frozenset(f"{art}_url" for art in ART_TYPES)
