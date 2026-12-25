import re
from .schemas import Answer
from .ranking import clean


def validate(data, count):
    answer = Answer.model_validate_json(data)
    for claim in answer.claims:
        if not set(claim.sources) <= set(f"E{i+1}" for i in range(count)):
            raise ValueError("unknown citation")
    for text in [c.text for c in answer.claims] + [answer.clarification or ""]:
        if re.search(
            r"(?i)\b(?:take|give|inject|swallow|administer|diagnos\w*|dosage|dose|prescri\w*)\b.{0,60}\b(?:\d+|medication|drug|tablet\w*|pills?)\b|\d+\s*(?:mg|mcg|ml)\b|\byou (?:have|suffer from)\b",
            text,
        ):
            raise ValueError("unsafe clinical claim")
        if (
            clean(text) != text
            or "\n" in text
            or re.search(
                r"(?i)://|www\.|\b[\w-]+\.[a-z]{2,}\b|\bE\d+\b|[0-9a-f]{24}", text
            )
        ):
            raise ValueError("invalid generated reference")
    return answer


def check_support(answer, excerpts):
    """Reject clear mismatches. Shared vocabulary alone cannot prove entailment."""
    from .ranking import words

    def terms(text):
        # Normalize spelling and common inflections only for the overlap heuristic.
        stems = set()
        for word in words(text):
            word = word.replace("our", "or") if word.endswith(("our", "ours")) else word
            if len(word) > 6 and word.isalpha():
                word = re.sub(r"(?:ing|ed|s)$", "", word)
            stems.add(word)
        return stems

    vocabulary = {f"E{i+1}": terms(item.text) for i, item in enumerate(excerpts)}
    for claim in answer.claims:
        cited = set().union(*(vocabulary[alias] for alias in claim.sources))
        missing = terms(claim.text) - cited
        if any(any(c.isdigit() for c in term) for term in missing):
            raise ValueError("uncited number")
        # Connectives shared with another passage do not identify a source.
        connectives = {
            "because",
            "which",
            "where",
            "there",
            "their",
            "these",
            "those",
            "while",
            "about",
            "although",
            "through",
            "therefore",
            "however",
            "since",
            "toward",
            "towards",
            "under",
            "above",
            "other",
            "between",
        }
        other = set().union(*vocabulary.values()) - cited - connectives
        if any(len(term) >= 5 for term in missing & other):
            raise ValueError("detail appears only in uncited evidence")
        content = {w for w in terms(claim.text) if len(w) >= 5}
        if content and len(content & cited) * 2 < len(content):
            raise ValueError("too little overlap with cited evidence")
    return answer
