# author: realcopacetic

"""
The art types an artwork serve handles and their URL params, with no imports, so
plugin.py reads them without opts.py.
"""

ART_TYPES = ("clearlogo", "background", "icon")
ART_URLS = frozenset(f"{art}_url" for art in ART_TYPES)
