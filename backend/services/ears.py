"""EARS (Easy Approach to Requirements Syntax) format validator.

Supported EARS patterns:
  Ubiquitous:   The system shall <action>
  Event-driven: When <trigger>, the system shall <action>
  State-driven: While <state>, the system shall <action>
  Conditional:  If <condition>, the system shall <action>
  Optional:     Where <feature>, the system shall <action>
"""
import re

_EARS_PATTERNS = [
    re.compile(r"^when\s+.+,?\s+the system shall\s+.+", re.IGNORECASE),
    re.compile(r"^while\s+.+,?\s+the system shall\s+.+", re.IGNORECASE),
    re.compile(r"^if\s+.+,?\s+the system shall\s+.+", re.IGNORECASE),
    re.compile(r"^where\s+.+,?\s+the system shall\s+.+", re.IGNORECASE),
    re.compile(r"^the system shall\s+.+", re.IGNORECASE),
]

_SUGGESTION_PREFIXES = ["When", "If", "While", "Where"]

# "the system must ...", "the app should ...": a subject and modal verb that
# the suggestion replaces with "the system shall".
_SUBJECT_MODAL_RE = re.compile(
    r"^(?:the\s+)?(?:system|app|application|user)\s+(?:must|should|will|shall|can|may)\s+",
    re.IGNORECASE,
)


def check_criterion(text: str) -> bool:
    """Return True if the criterion matches any EARS pattern."""
    t = text.strip()
    return any(p.match(t) for p in _EARS_PATTERNS)


def _action(text: str) -> str:
    return _SUBJECT_MODAL_RE.sub("", text.strip()).rstrip(".")


def suggest(text: str) -> str:
    """Rewrite a non conforming criterion in EARS form.

    A criterion that already opens with When, If, While or Where keeps its
    own clause ("If the file is empty, warn the user" becomes "If the file
    is empty, the system shall warn the user"); anything else gets a
    placeholder trigger in front.
    """
    t = text.strip()
    first_word = t.split()[0] if t else ""
    prefix = next((p for p in _SUGGESTION_PREFIXES if first_word.lower() == p.lower()), None)
    if prefix:
        clause, comma, rest = t.partition(",")
        clause = prefix + clause[len(first_word):]
        if comma and rest.strip():
            return f"{clause}, the system shall {_action(rest)}"
        return f"{clause.rstrip('.')}, the system shall [action]"
    return f"When [condition], the system shall {_action(t)}"


def validate_criteria(criteria: list[str]) -> list[dict]:
    """
    Validate a list of acceptance criteria strings.

    Returns a list of warning objects for non-conforming items:
      { "index": int, "text": str, "suggestion": str }
    """
    warnings = []
    for i, ac in enumerate(criteria):
        if not check_criterion(ac):
            warnings.append({"index": i, "text": ac, "suggestion": suggest(ac)})
    return warnings
