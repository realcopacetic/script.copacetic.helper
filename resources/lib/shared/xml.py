# author: realcopacetic

"""
XML for the skin builder: dicts written as Kodi include, variable and
expression files, files merged and read back. Used by builders/ and
shared/keyboard.py.
"""

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import replace_file


def xml_files(folder: str | Path) -> dict[str, ET.ElementTree]:
    """
    A folder's .xml files, each parsed on its own, by name; one that fails to parse
    is left out (logged).

    :param folder: The folder; none when it's missing.
    :return: {file stem: ElementTree}.
    """
    trees = {}
    for path in sorted(Path(folder).glob("*.xml")):
        try:
            with open(path, "rb") as file:
                trees[path.stem] = ET.parse(file)
        except (ET.ParseError, OSError) as e:
            log.error(f"xml_files → Error parsing XML file '{path}' --> {e}")
    return trees


def write_xml(path: str | Path, root: ET.Element) -> tuple[bool, str]:
    """
    Write an element indented, as UTF-8, atomically (replace_file); no write when
    the file already holds those bytes.

    :param path: The file.
    :param root: The document's root element.
    :return: True when the file was written, and the bytes' SHA-256 hex digest.
    """
    path = Path(path)
    ET.indent(root, space="  ")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    digest = hashlib.sha256(data).hexdigest()
    if path.is_file() and path.read_bytes() == data:
        log.debug(f"write_xml → XML file '{path}' unchanged")
        return False, digest
    replace_file(path, data)
    log.debug(f"write_xml → XML file '{path}' updated successfully.")
    return True, digest


def simple_dict_to_xml(
    data: dict, element_tag: str, sub_element_tag: str = "value"
) -> ET.Element:
    """
    An includes element with one element_tag per key: a string its text, a list of
    dicts one sub_element_tag each (its "value" the text, other keys attributes).

    :param data: Name to a string or a list of dicts.
    :param element_tag: The outer elements' tag (variable, expression).
    :param sub_element_tag: A list item's tag.
    :return: The root element.
    """
    root = ET.Element("includes")
    for outer_key, outer_value in data.items():
        if isinstance(outer_value, str):
            ET.SubElement(root, element_tag, name=outer_key).text = outer_value
        elif isinstance(outer_value, list) and all(
            isinstance(item, dict) for item in outer_value
        ):
            outer_elem = ET.SubElement(root, element_tag, name=outer_key)
            for item in outer_value:
                sub_elem = ET.SubElement(outer_elem, sub_element_tag)
                for attr, val in item.items():
                    if attr == "value":
                        sub_elem.text = val
                    else:
                        sub_elem.set(attr, val)
        else:
            log.debug(
                f"simple_dict_to_xml: Unsupported data type for '{outer_key}': "
                f"{type(outer_value)}"
            )
    return root


class XMLMerger:
    """
    Merges XML files across multiple folders grouped by their <mapping> tags.
    Outputs a single aggregated ET.Element per mapping.
    """

    def __init__(
        self,
        base_folder: str | Path,
        subfolders: list[str] | None = None,
        **read_kwargs: str,
    ) -> None:
        """
        Initialises class with kwargs passed from BUILDER_CONFIG for each
        individual xml builder.

        :param base_folder: Base directory containing XML subfolders.
        :param subfolders: List of subfolders to search and merge XML from.
        :param read_kwargs: Keyword arguments defining XML structure tags.
        """
        self.base_folder = Path(base_folder)
        self.subfolders = subfolders or []
        self.root_tag = read_kwargs.get("root_tag", "xml")
        self.container_tag = read_kwargs.get("container_tag", "includes")
        self.element_tag = read_kwargs.get("element_tag", "template")

    def _merge_xml_files(self, folder_path: Path):
        """
        Lazily reads each XML file of a single folder.

        :param folder_path: Path to a subfolder containing XML files.
        :yields: Tuples of (mapping_name, the file's element_tag elements).
        """
        for file_path, tree in xml_files(folder_path).items():
            root = tree.getroot()
            mapping_name = root.findtext("mapping", "none").strip()
            container = root.find(self.container_tag)
            if container is None:
                log.debug(
                    f"{self.__class__.__name__} → No container <{self.container_tag}> in {file_path}. Skipping file."
                )
                continue
            elements = container.findall(self.element_tag)
            yield mapping_name, elements

    def yield_merged_data(self):
        """
        Lazily yields XML data grouped by mapping name.

        :yields: Tuples of (mapping_name, ET.Element root).
        """
        for subfolder in self.subfolders:
            folder_path = self.base_folder / subfolder
            if not folder_path.exists():
                log.debug(
                    f"{self.__class__.__name__} → Folder {folder_path} does not exist. Skipping."
                )
                continue
            for mapping_name, elements in self._merge_xml_files(folder_path):
                yield mapping_name, self._build_merged_xml(mapping_name, elements)

    def _build_merged_xml(self, mapping: str, elements: list[ET.Element]) -> ET.Element:
        """
        Builds a single merged ET.Element for a given mapping.

        :param mapping: The mapping name for the XML elements.
        :param elements: List of ET.Elements to merge.
        :return: Merged ET.Element.
        """
        merged_root = ET.Element(self.root_tag)
        merged_mapping = ET.SubElement(merged_root, "mapping")
        merged_mapping.text = mapping
        merged_container = ET.SubElement(merged_root, self.container_tag)
        merged_container.extend(elements)
        return merged_root


class XMLDictConverter:
    """
    Converts between XML ElementTrees and structured dictionaries.
    """

    ATTR_PREFIX = "@"
    TEXT_KEY = "#text"
    CHILD_KEY = "#children"

    def __init__(self, root_element: ET.Element | None, **kwargs) -> None:
        """
        Initialises class with kwargs passed from BUILDER_CONFIG for each
        individual xml builder.

        :param root_element: Root element of the XML to convert.
        :param kwargs: XML parsing options (container and element tags).
        """
        self.root = root_element
        self.root_tag = kwargs.get("root_tag")
        self.container_tag = kwargs.get("container_tag", self.root_tag)
        self.element_tag = kwargs.get("element_tag")
        self.mapping_tag = kwargs.get("mapping_tag")
        self.sub_element_tag = kwargs.get("sub_element_tag")

    def xml_to_dict(self):
        """
        Converts an XML tree into a structured dictionary.

        :return: Structured dictionary representation of the XML.
        """
        output_dict = {
            self.mapping_tag: self.root.findtext(
                self.mapping_tag, default="none"
            ).lower(),
            self.container_tag: {},
        }

        container = self.root.find(self.container_tag)
        if container is None:
            log.warning(
                f"{self.__class__.__name__} → Missing container tag <{self.container_tag}>."
            )
            return output_dict

        for element in container.findall(self.element_tag):
            template_dict = {}

            index_elem = element.find("index")
            range_elem = element.find("range")
            items_elem = element.find("items")
            filter_elem = element.find("filter")

            if filter_elem is not None:
                template_dict["filter"] = filter_elem.text.strip()

            from_elem = element.find("templates_from")
            if from_elem is not None:
                raw = from_elem.text.strip()
                template_dict["templates_from"] = (
                    [m.strip() for m in raw.split(",")] if "," in raw else raw
                )

            items_from_elem = element.find("items_from")
            if items_from_elem is not None:
                template_dict["items_from"] = items_from_elem.text.strip()

            if index_elem is not None:
                template_dict["index"] = {
                    f"{self.ATTR_PREFIX}start": index_elem.get("start", "1")
                }
                if index_elem.get("end"):
                    template_dict["index"][f"{self.ATTR_PREFIX}end"] = index_elem.get(
                        "end"
                    )
            if range_elem is not None:
                template_dict["range"] = {
                    f"{self.ATTR_PREFIX}{attr}": range_elem.get(attr)
                    for attr in ("start", "end", "step")
                    if range_elem.get(attr)
                }

            if items_elem is not None:
                items = [item.strip() for item in items_elem.text.split(",")]
                template_dict["items"] = items

            include_elem = element.find(self.sub_element_tag)
            if include_elem is None or "name" not in include_elem.attrib:
                log.debug(
                    f"{self.__class__.__name__} → Missing or invalid {self.sub_element_tag} tag in element."
                )
                continue

            template_key = include_elem.get("name")

            try:
                include_dict = self.element_to_dict(include_elem)
                template_dict[self.sub_element_tag] = include_dict[self.sub_element_tag]
                template_dict[self.sub_element_tag][
                    f"{self.ATTR_PREFIX}name"
                ] = template_key

                output_dict[self.container_tag][template_key] = template_dict

            except Exception:
                log.exception(
                    f"{self.__class__.__name__} → Error processing element "
                    f"'{template_key}'",
                    log.DEBUG,
                )
                continue

        return output_dict

    def element_to_dict(self, element: ET.Element):
        """
        Recursively converts an XML element into a dictionary. Children are
        kept in document order under ``#children``, so sibling layer order
        survives the round trip.

        :param element: XML element to convert.
        :return: Dictionary representation of the element.
        """
        node_dict = {element.tag: {} if element.attrib or list(element) else ""}

        for attr, val in element.attrib.items():
            node_dict[element.tag][f"{self.ATTR_PREFIX}{attr}"] = val

        children = list(element)

        if children:
            node_dict[element.tag][self.CHILD_KEY] = [
                self.element_to_dict(child) for child in children
            ]

        text = (element.text or "").strip()
        if text:
            if children or element.attrib:
                node_dict[element.tag][self.TEXT_KEY] = text
            else:
                node_dict[element.tag] = text

        return node_dict

    def dict_to_xml(self, data_dict) -> ET.Element:
        """
        Converts a structured dictionary back into an XML Element,
        explicitly handling lists to avoid unwanted wrappers.

        :param data_dict: Structured dictionary to convert.
        :param root_tag: Tag name for the root XML element.
        :return: XML Element representing the structured dictionary.
        """
        root_elem = ET.Element(self.root_tag)

        for key, value in data_dict.items():
            try:
                if isinstance(value, dict):
                    for inner_key, inner_value in value.items():
                        if isinstance(inner_value, list):
                            for item in inner_value:
                                child_elem = self.dict_to_element({inner_key: item})
                                root_elem.append(child_elem)
                        else:
                            child_elem = self.dict_to_element({inner_key: inner_value})
                            root_elem.append(child_elem)
                elif isinstance(value, list):
                    for item in value:
                        child_elem = self.dict_to_element({key: item})
                        root_elem.append(child_elem)
                else:
                    child_elem = self.dict_to_element({key: value})
                    root_elem.append(child_elem)

            except Exception:
                log.exception(
                    f"{self.__class__.__name__} → Error converting '{key}'", log.DEBUG
                )

        return root_elem

    def dict_to_element(self, data, parent_tag: str | None = None) -> ET.Element:
        """
        Recursively converts dictionary elements into XML elements without
        creating extra wrapper tags for lists.

        :param data: Dictionary to convert into XML.
        :param parent_tag: Optional parent XML tag.
        :return: XML Element representing the dictionary entry.
        """
        if not isinstance(data, dict):
            elem = ET.Element(parent_tag or "item")
            elem.text = str(data)
            return elem

        tag = parent_tag or next(iter(data))
        elem_data = data if parent_tag else data[tag]

        elem = ET.Element(tag)

        if isinstance(elem_data, dict):
            for k, v in elem_data.items():
                if k.startswith(self.ATTR_PREFIX):
                    elem.set(k[len(self.ATTR_PREFIX) :], v)
                elif k == self.TEXT_KEY:
                    elem.text = v
                elif k == self.CHILD_KEY:
                    for child_item in v:
                        elem.append(self.dict_to_element(child_item))
                elif isinstance(v, list):
                    for child_item in v:
                        child = self.dict_to_element({k: child_item})
                        elem.append(child)
                else:
                    child = self.dict_to_element({k: v})
                    elem.append(child)
        elif isinstance(elem_data, list):
            for item in elem_data:
                child = self.dict_to_element(item, parent_tag=tag)
                elem.append(child)
        elif elem_data != "":
            elem.text = str(elem_data)

        return elem
