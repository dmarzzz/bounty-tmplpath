"""Loaders: where template text comes from.

A loader maps a template name such as ``"mail/welcome.txt"`` to its source
text. Names always use ``/`` as the separator, whatever the operating system.
"""
import os


class TemplateNotFound(LookupError):
    """Raised when a loader has no template under the requested name."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


def split_template_path(template):
    """Split a template name into path segments that are safe to join onto
    a search path. Empty segments and ``.`` are dropped. A segment that could
    leave the search path (``..``, or one containing an OS separator) raises
    :class:`TemplateNotFound`.
    """
    segments = []
    for segment in template.split("/"):
        if segment in ("", "."):
            continue
        has_separator = os.sep in segment or (os.altsep and os.altsep in segment)
        if segment == os.pardir or has_separator:
            raise TemplateNotFound(template)
        segments.append(segment)
    return segments


class BaseLoader:
    """Interface every loader implements."""

    def get_source(self, template):
        """Return ``(source, filename, uptodate)`` for ``template``.

        ``filename`` is the file the source came from, or ``None``.
        ``uptodate`` is a function returning ``False`` once the source has
        changed since it was read.
        """
        raise TemplateNotFound(template)

    def list_templates(self):
        """Return the sorted names of every template this loader can load."""
        raise TypeError("this loader cannot list its templates")

    def load(self, template):
        """Return only the source text of ``template``."""
        return self.get_source(template)[0]


class FileSystemLoader(BaseLoader):
    """Load templates from one or more directories.

    ``searchpath`` is a directory or a sequence of directories (``str`` or
    ``os.PathLike``). Directories are tried in the order given and the first
    one holding the template wins::

        loader = FileSystemLoader(["site/templates", "shared/templates"])
    """

    def __init__(self, searchpath, encoding="utf-8", followlinks=False, path_transform=None):
        if isinstance(searchpath, (str, os.PathLike)):
            searchpath = [searchpath]
        self.searchpath = [os.fspath(path) for path in searchpath]
        self.encoding = encoding
        self.followlinks = followlinks
        self.path_transform = path_transform

    def _lookup_name(self, template):
        """The name to look up: the requested one, through path_transform when set."""
        return template if self.path_transform is None else self.path_transform(template)

    def get_source(self, template):
        requested = template
        template = self._lookup_name(template)
        try:
            segments = split_template_path(template)
        except TemplateNotFound:
            raise TemplateNotFound(requested) from None
        for root in self.searchpath:
            filename = os.path.join(root, *segments)
            if os.path.isfile(filename):
                break
        else:
            raise TemplateNotFound(requested)

        with open(filename, encoding=self.encoding) as handle:
            source = handle.read()
        mtime = os.path.getmtime(filename)

        def uptodate():
            try:
                return os.path.getmtime(filename) == mtime
            except OSError:
                return False

        return source, os.path.normpath(filename), uptodate

    def list_templates(self):
        found = set()
        for root in self.searchpath:
            for dirpath, _, filenames in os.walk(root, followlinks=self.followlinks):
                for filename in filenames:
                    relative = os.path.relpath(os.path.join(dirpath, filename), root)
                    found.add(relative.replace(os.sep, "/"))
        return sorted(found)


class DictLoader(BaseLoader):
    """Load templates from a mapping of name to source text."""

    def __init__(self, mapping, path_transform=None):
        self.mapping = mapping
        self.path_transform = path_transform

    def get_source(self, template):
        requested = template
        if self.path_transform is not None:
            template = self.path_transform(template)
        if template not in self.mapping:
            raise TemplateNotFound(requested)
        source = self.mapping[template]
        return source, None, lambda: source == self.mapping.get(template)

    def list_templates(self):
        return sorted(self.mapping)


class ChoiceLoader(BaseLoader):
    """Try several loaders in order and use the first that has the template."""

    def __init__(self, loaders, path_transform=None):
        self.loaders = list(loaders)
        self.path_transform = path_transform

    def get_source(self, template):
        requested = template
        if self.path_transform is not None:
            # Transformed once here; the children may transform again on their own
            template = self.path_transform(template)
        for loader in self.loaders:
            try:
                return loader.get_source(template)
            except TemplateNotFound:
                continue
        raise TemplateNotFound(requested)

    def list_templates(self):
        found = set()
        for loader in self.loaders:
            found.update(loader.list_templates())
        return sorted(found)
