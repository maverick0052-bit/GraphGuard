from __future__ import annotations

import posixpath


def resolve_import_path(
    current_path: str, module: str, language: str, available_paths: set[str]
) -> tuple[str | None, str]:
    """Resolve only explicit paths within one indexed repository."""
    if language == "typescript":
        if not module.startswith("."):
            return None, "external_package"
        base = posixpath.normpath(posixpath.join(posixpath.dirname(current_path), module))
        candidates = [base + suffix for suffix in (".ts", ".tsx", ".js", ".jsx")]
        candidates += [
            posixpath.join(base, "index" + suffix) for suffix in (".ts", ".tsx", ".js", ".jsx")
        ]
    elif language == "python":
        if module.startswith("."):
            level = len(module) - len(module.lstrip("."))
            base = posixpath.dirname(current_path)
            for _ in range(level - 1):
                base = posixpath.join(base, "..")
            tail = module[level:].replace(".", "/")
            base = posixpath.normpath(posixpath.join(base, tail))
        else:
            base = module.replace(".", "/")
        candidates = [base + ".py", posixpath.join(base, "__init__.py")]
    else:
        return None, "unsupported_language"
    if base.startswith(("../", "/")) or base in {"..", "."}:
        return None, "path_escape_or_empty"
    matches = sorted(set(candidates) & available_paths)
    if len(matches) == 1:
        return matches[0], "resolved"
    if matches:
        return None, "ambiguous_local_import"
    return None, "module_not_indexed"
