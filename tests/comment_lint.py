"""
Check the helper's Python against the comment bar: every module has a docstring,
no comment runs past 88 columns, and a comment block over two lines is a warning.
Errors exit 1.
"""

import ast
import sys
import tokenize
from pathlib import Path

HELPER = Path(__file__).resolve().parent.parent
GENERATED = "# ---"  # tests/genre_snapshot.py's markers end the note above them


def modules() -> list[Path]:
    """The entry files at the helper root and everything under ``resources/lib``."""
    return sorted(HELPER.glob("*.py")) + sorted(
        (HELPER / "resources/lib").rglob("*.py")
    )


def blocks(path: Path) -> list[list[tokenize.TokenInfo]]:
    """
    Runs of whole-line comments on consecutive lines at one indent, split at a
    generated-block marker; an inline comment is a run of its own.
    """
    with tokenize.open(path) as file:
        comments = [
            token
            for token in tokenize.generate_tokens(file.readline)
            if token.type == tokenize.COMMENT
        ]
    runs = []
    for token in comments:
        whole = token.line.lstrip().startswith("#")
        last = runs[-1][-1] if runs else None
        if (
            whole
            and last
            and last.line.lstrip().startswith("#")
            and token.start == (last.start[0] + 1, last.start[1])
            and not token.string.startswith(GENERATED)
        ):
            runs[-1].append(token)
        else:
            runs.append([token])
    return runs


def main() -> None:
    errors = warnings = 0
    for path in modules():
        name = path.relative_to(HELPER)
        if not ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))):
            print(f"error    {name}:1  no module docstring")
            errors += 1
        for run in blocks(path):
            if wide := [token for token in run if token.end[1] > 88]:
                print(f"error    {name}:{wide[0].start[0]}  comment past 88 columns")
                errors += 1
            if len(run) > 2:
                print(f"warning  {name}:{run[0].start[0]}  comment of {len(run)} lines")
                warnings += 1
    print(f"\n{errors} errors, {warnings} warnings")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
