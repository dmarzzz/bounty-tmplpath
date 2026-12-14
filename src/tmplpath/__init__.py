"""tmplpath: find, read and fill in template files. No dependencies."""
import string

from .loaders import (
    BaseLoader,
    ChoiceLoader,
    DictLoader,
    FileSystemLoader,
    TemplateNotFound,
    normalize_template_name,
    split_template_path,
)

__version__ = "0.1.0"

__all__ = [
    "BaseLoader",
    "ChoiceLoader",
    "DictLoader",
    "FileSystemLoader",
    "TemplateNotFound",
    "normalize_template_name",
    "render",
    "split_template_path",
]


def render(loader, template, **values):
    """Load ``template`` from ``loader`` and fill in its ``$name`` and
    ``${name}`` placeholders from ``values``. A placeholder with no value
    raises ``KeyError``; write ``$$`` for a literal dollar sign.
    """
    return string.Template(loader.load(template)).substitute(values)
