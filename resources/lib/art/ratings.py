# author: realcopacetic

"""
Age tiers for the background slideshow: which certificates a tier lets through, read
from the skin's rating systems mapping. Used by slideshow.py.
"""

import re

from resources.lib.shared.json import read_json
from resources.lib.shared.utilities import TEMPLATES, skin_path

RATING_SYSTEMS = f"{TEMPLATES}/mappings/mappings_rating_systems.json"


class Ratings:
    """
    The certificates up to one age tier. The skin's mapping lists its tiers youngest
    first (``"tiers": {tier: [certificates]}``). The last lets everything through, an
    unknown one nothing.
    """

    def __init__(self, tier: str, unrated: bool) -> None:
        """
        :param tier: The oldest tier let through.
        :param unrated: Let through what has no certificate, or none the tiers know.
        """
        mapping = read_json(skin_path(RATING_SYSTEMS), {}).get("rating_systems", {})
        tiers = mapping.get("tiers", {})
        self.ranks = {
            rung.replace("-", ""): rank
            for rank, rungs in enumerate(tiers.values())
            for rung in rungs
        }
        self.limit = list(tiers).index(tier) if tier in tiers else -1
        self.unrated = unrated and tier in tiers
        self.everything = tier in tiers and self.limit == len(tiers) - 1
        # "UK:15", "Rated PG", "FSK 12": a country or a board before the certificate.
        boards = "|".join(map(re.escape, ("RATED", *mapping.get("items", ()))))
        self.prefix = re.compile(rf"^.*:|\b(?:{boards})\s*")

    def allow(self, rating: str) -> bool:
        """
        Whether a certificate is within the tier. Any older one in the text rules it
        out; text that isn't only certificates ("NR", "15 / Btl") counts as unrated.

        :param rating: The library's certificate text, as scraped or from an NFO.
        :return: True when its art may show.
        """
        text = re.sub(r"[+-]", "", rating.upper())
        parts = [self.prefix.sub("", part).strip() for part in text.split("/")]
        ranks = [self.ranks.get(part) for part in parts]
        words = [self.ranks.get(word) for word in re.split(r"\W+", text)]
        if any(rank is not None and rank > self.limit for rank in ranks + words):
            return False
        return self.unrated or None not in ranks
