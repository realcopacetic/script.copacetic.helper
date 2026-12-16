# author: realcopacetic

"""
Which builder handles each template folder and how its output is written, plus the
resolvers' read-side folders. Used by build_elements.py and templates.py.
"""

from functools import partial

from resources.lib.builders.modules import (
    ExpressionsBuilder,
    IncludesBuilder,
    VariablesBuilder,
    fold_constants,
)
from resources.lib.shared.utilities import (
    EXPRESSIONS,
    INCLUDES,
    VARIABLES,
)
from resources.lib.shared.xml import XMLDictConverter, simple_dict_to_xml

BUILDER_CONFIG = {
    "variables": {
        "module": VariablesBuilder,
        "write_path": VARIABLES,
        "to_xml": partial(simple_dict_to_xml, element_tag="variable"),
    },
    "includes": {
        "module": IncludesBuilder,
        "read_kwargs": {
            "root_tag": "xml",
            "mapping_tag": "mapping",
            "container_tag": "includes",
            "element_tag": "template",
            "sub_element_tag": "include",
        },
        "write_path": INCLUDES,
        "to_xml": XMLDictConverter(None, root_tag="includes").dict_to_xml,
    },
    "expressions": {
        "module": ExpressionsBuilder,
        "write_path": EXPRESSIONS,
        "to_xml": partial(simple_dict_to_xml, element_tag="expression"),
        # Whole-file pass over the merged output, before it is written.
        "finish": fold_constants,
    },
}

# Read-side resolver inputs, resolved on demand and never written by a builder.
MAPPINGS_FOLDER = "mappings"
CONFIGS_FOLDER = "configs"
CONTROLS_FOLDER = "controls"
RESOLVER_SUBFOLDERS = (MAPPINGS_FOLDER, CONFIGS_FOLDER, CONTROLS_FOLDER)

# Every template folder a skin may provide; deriving the builder half from
# BUILDER_CONFIG keeps it in sync when a builder is added.
TEMPLATE_SUBFOLDERS = (*RESOLVER_SUBFOLDERS, *BUILDER_CONFIG)
