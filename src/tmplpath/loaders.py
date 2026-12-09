"""Loaders: where template text comes from.

A loader maps a template name such as ``"mail/welcome.txt"`` to its source
text. Names always use ``/`` as the separator, whatever the operating system.
"""
import fnmatch
import os
import re


class TemplateNotFound(LookupError):
    """Raised when a loader has no template under the requested name."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def validate_template_name(name):
    """Return ``None`` when ``name`` is a name a loader may be asked for.

    Raises :class:`TemplateNotFound` for anything that should never reach the
    file system: a non-``str``, an empty name, a name starting with ``/`` or
    ``\\``, a Windows drive prefix or a control character.
    """
    if not isinstance(name, str) or not name:
        raise TemplateNotFound(name)
    if name[0] in "/\\":
        raise TemplateNotFound(name)
    if _DRIVE_RE.match(name):
        raise TemplateNotFound(name)
    for char in name:
        if ord(char) < 32 or ord(char) == 127:
            raise TemplateNotFound(name)
    return None


def split_template_path(template):
    """Split a template name into path segments that are safe to join onto
    a search path. Empty segments and ``.`` are dropped. A segment that could
    leave the search path (``..``, or one containing an OS separator) raises
    :class:`TemplateNotFound`.
    """
    validate_template_name(template)
    segments = []
    for segment in template.split("/"):
        if segment in ("", "."):
            continue
        has_separator = os.sep in segment or (os.altsep and os.altsep in segment)
        if segment == os.pardir or has_separator:
            raise TemplateNotFound(template)
        segments.append(segment)
    return segments


def normalize_template_name(name):
    """Resolve ``.`` and ``..`` inside ``name`` and return the remaining segments
    joined with ``/``. Raises :class:`TemplateNotFound` when a ``..`` has nothing
    to remove, when no segment remains, or on a segment carrying an OS separator.
    """
    segments = []
    for segment in name.split("/"):
        if segment in ("", "."):
            continue
        if segment == os.pardir:
            if not segments:
                raise TemplateNotFound(name)
            segments.pop()
        elif os.sep in segment or (os.altsep and os.altsep in segment):
            raise TemplateNotFound(name)
        else:
            segments.append(segment)
    if not segments:
        raise TemplateNotFound(name)
    return "/".join(segments)


def _expand(path):
    """Expand environment variables, then a leading ``~``. Unset vars stay."""
    return os.path.expanduser(os.path.expandvars(path))


class BaseLoader:
    """Interface every loader implements."""

    def add_filter(self, rule):
        """Register a rule hiding matching names from ``list_templates``."""
        if not isinstance(rule, (str, re.Pattern)) and not callable(rule):
            raise TypeError("rule must be a str, a compiled regex or a callable")
        filters = getattr(self, "_filters", None)
        if filters is None:
            filters = self._filters = []
        filters.append(rule)

    def clear_filters(self):
        """Remove every listing filter."""
        self._filters = []

    def _is_hidden(self, name):
        for rule in getattr(self, "_filters", ()):
            if isinstance(rule, str):
                if fnmatch.fnmatchcase(name, rule):
                    return True
            elif isinstance(rule, re.Pattern):
                if rule.search(name):
                    return True
            elif rule(name):
                return True
        return False

    def _filter(self, names):
        return [name for name in names if not self._is_hidden(name)]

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


def _priority_sorted(entries):
    """Normalize search path entries to plain paths, honouring ``(path, priority)``
    pairs: higher priority first, ties kept in the order given."""
    ordered, paths = [], []
    for index, entry in enumerate(entries):
        if isinstance(entry, os.PathLike) or isinstance(entry, str):
            path, priority = entry, 0
        else:
            try:
                path, priority = entry
            except (TypeError, ValueError):
                raise TypeError(
                    f"search path entry {index} must be a path or a (path, priority) pair"
                ) from None
            if isinstance(priority, bool) or not isinstance(priority, int):
                raise TypeError(
                    f"priority of search path entry {index} must be an int, not {priority!r}"
                )
        ordered.append((-priority, index, os.fspath(path)))
    ordered.sort()
    return [path for _, _, path in ordered]


class FileSystemLoader(BaseLoader):
    """Load templates from one or more directories.

    ``searchpath`` is a directory or a sequence of directories (``str`` or
    ``os.PathLike``). Directories are tried in the order given and the first
    one holding the template wins::

        loader = FileSystemLoader(["site/templates", "shared/templates"])
    """

    def __init__(self, searchpath, encoding="utf-8", followlinks=False,
                 fallback_searchpath=None, path_transform=None):
        if isinstance(searchpath, (str, os.PathLike)):
            searchpath = [searchpath]
        self.searchpath = [_expand(path) for path in _priority_sorted(searchpath)]
        if fallback_searchpath is None:
            fallback_searchpath = []
        elif isinstance(fallback_searchpath, (str, os.PathLike)):
            fallback_searchpath = [fallback_searchpath]
        self.fallback_searchpath = [_expand(path) for path in _priority_sorted(fallback_searchpath)]
        self.encoding = encoding
        self.followlinks = followlinks
        self.path_cache = {}
        self.path_transform = path_transform

    def clear_cache(self):
        """Forget every remembered location."""
        self.path_cache.clear()

    def get_source(self, template):
        name = self.path_transform(template) if self.path_transform else template
        validate_template_name(name)
        filename = self.path_cache.get(template)
        if filename is not None and not os.path.isfile(filename):
            del self.path_cache[template]
            filename = None
        if filename is None:
            segments = normalize_template_name(name).split("/")
            for root in self.searchpath + self.fallback_searchpath:
                candidate = os.path.join(root, *segments)
                if os.path.isfile(candidate):
                    filename = candidate
                    break
            else:
                raise TemplateNotFound(template)
            self.path_cache[template] = filename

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
        for root in self.searchpath + self.fallback_searchpath:
            for dirpath, _, filenames in os.walk(root, followlinks=self.followlinks):
                for filename in filenames:
                    relative = os.path.relpath(os.path.join(dirpath, filename), root)
                    found.add(relative.replace(os.sep, "/"))
        return self._filter(sorted(found))


class DictLoader(BaseLoader):
    """Load templates from a mapping of name to source text."""

    def __init__(self, mapping, path_transform=None):
        self.mapping = mapping
        self.path_transform = path_transform

    def get_source(self, template):
        validate_template_name(template)
        name = self.path_transform(template) if self.path_transform else template
        if name not in self.mapping:
            raise TemplateNotFound(template)
        source = self.mapping[name]
        return source, None, lambda: source == self.mapping.get(name)

    def list_templates(self):
        return self._filter(sorted(self.mapping))


class ChoiceLoader(BaseLoader):
    """Try several loaders in order and use the first that has the template."""

    def __init__(self, loaders, path_transform=None):
        self.loaders = list(loaders)
        self.path_transform = path_transform

    def get_source(self, template):
        name = self.path_transform(template) if self.path_transform else template
        for loader in self.loaders:
            try:
                return loader.get_source(name)
            except TemplateNotFound:
                continue
        raise TemplateNotFound(template)

    def list_templates(self):
        found = set()
        for loader in self.loaders:
            found.update(loader.list_templates())
        return self._filter(sorted(found))
