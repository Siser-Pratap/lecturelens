"""Text clean-up shared by chat, notes and quiz."""

import re

LATEX_REPLACEMENTS = [
    (r"\\mathcal\{O\}", "O"), (r"\\Theta", "Θ"), (r"\\Omega", "Ω"), (r"\\times", "×"),
    (r"\\cdot", "·"), (r"\\le(q)?\b", "≤"), (r"\\ge(q)?\b", "≥"), (r"\\log\b", "log"),
    (r"\\(text|mathrm)\{([^{}]*)\}", r"\2"),
]


def strip_latex(text: str) -> str:
    """'$O(n \\log n)$' -> 'O(n log n)'. Only touches short inline $...$ spans, not code."""
    def plain(match: re.Match) -> str:
        inner = match.group(1)
        for pattern, repl in LATEX_REPLACEMENTS:
            inner = re.sub(pattern, repl, inner)
        return re.sub(r"\s+", " ", inner).strip()

    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.S)  # leave code untouched
    return "".join(p if p.startswith("`") else re.sub(r"\$(\S(?:[^$\n]{0,78}\S)?)\$", plain, p) for p in parts)
