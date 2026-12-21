"""The in-memory search structure every classification path uses.

One index serves all three ways a seller finds their category (describing the business, searching, browsing) and
the discovery pipeline's name-only guess. It is built from the database's taxonomy (`TaxonomyService.index`) or,
when the database has none yet, from the seed file, so the two can never disagree about what a word means.
"""

from __future__ import annotations

import difflib
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.domains.taxonomy.text import normalize

# Old keyword classifier's industry order, kept as the tie-break so a tie resolves the way it always has.
INDUSTRY_ORDER = ("construction", "plumbing", "electrical", "restaurant", "medical_clinic", "dental", "legal",
                  "accounting", "education", "beauty", "resort", "retail", "auto_repair", "general")
FUZZY_MIN_LENGTH = 5
FUZZY_RATIO = 0.84
FUZZY_FACTOR = 0.7  # a misspelt word is weaker evidence than a spelt one


@dataclass(frozen=True)
class IndexTerm:
    phrase: str  # normalized
    weight: float = 1.0  # broad terms (fit many trades) weigh 0.5
    language: str | None = None
    country: str | None = None


@dataclass(frozen=True)
class IndexNode:
    key: str
    name: str
    seller_name: str
    industry: str
    parent_key: str | None = None
    description: str = ""
    examples: tuple[str, ...] = ()
    countries: tuple[str, ...] = ()  # empty: everywhere
    terms: tuple[IndexTerm, ...] = ()
    names: tuple[tuple[str, str], ...] = ()  # (language, seller-facing name)
    active: bool = True
    sort_order: int = 0


@dataclass(frozen=True)
class Hit:
    node_key: str
    phrase: str
    weight: float
    start: int
    end: int
    fuzzy: bool = False
    matched: str = ""  # the seller's words (differ from `phrase` when fuzzy or plural)


@dataclass
class Candidate:
    node_key: str
    score: float
    evidence: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SearchMatch:
    node_key: str
    matched: str
    rank: float


class TaxonomyIndex:
    def __init__(self, nodes: Iterable[IndexNode]) -> None:
        self.nodes: dict[str, IndexNode] = {}
        self.children: dict[str | None, list[str]] = defaultdict(list)
        self._by_first: dict[str, list[tuple[tuple[str, ...], str, IndexTerm]]] = defaultdict(list)
        self._single_words: dict[str, list[tuple[str, IndexTerm]]] = defaultdict(list)
        for node in sorted(nodes, key=lambda n: n.sort_order):
            self.nodes[node.key] = node
        for node in self.nodes.values():
            self.children[node.parent_key].append(node.key)
            if not node.active:
                continue
            for term in node.terms:
                for variant in _variants(term.phrase):
                    words = tuple(variant.split())
                    if words:
                        self._by_first[words[0]].append((words, node.key, term))
                        if len(words) == 1 and len(variant) >= FUZZY_MIN_LENGTH:
                            self._single_words[variant].append((node.key, term))

    # --- Structure ---------------------------------------------------------------------------------
    def node(self, key: str) -> IndexNode | None:
        return self.nodes.get(key)

    def ancestors(self, key: str) -> list[str]:
        out, node = [], self.nodes.get(key)
        while node and node.parent_key:
            out.append(node.parent_key)
            node = self.nodes.get(node.parent_key)
        return out

    def related(self, a: str, b: str) -> bool:
        return a == b or a in self.ancestors(b) or b in self.ancestors(a)

    def active_children(self, key: str | None) -> list[IndexNode]:
        return [self.nodes[k] for k in self.children.get(key, []) if self.nodes[k].active]

    # --- Matching ----------------------------------------------------------------------------------
    def match(self, text: str, *, fuzzy: bool = False) -> list[Hit]:
        """Every taxonomy term in the text, longest first: "car wash" claims both words, so "car" alone (auto
        repair) doesn't also count. A span that several categories share ("repair shop") counts for each."""
        words = normalize(text).split()
        found: list[Hit] = []
        for i, word in enumerate(words):
            for phrase, key, term in self._by_first.get(word, ()):
                if tuple(words[i:i + len(phrase)]) == phrase:
                    # A longer phrase is more specific evidence: "aircon repair" says more than "aircon".
                    weight = term.weight * min(1.5, 1 + 0.25 * (len(phrase) - 1))
                    found.append(Hit(key, term.phrase, weight, i, i + len(phrase), matched=" ".join(phrase)))
        found.sort(key=lambda h: (-(h.end - h.start), h.start))
        taken: set[int] = set()
        accepted: list[Hit] = []
        claimed: dict[tuple[int, int], bool] = {}
        for hit in found:
            span = set(range(hit.start, hit.end))
            if (hit.start, hit.end) in claimed or not span & taken:
                accepted.append(hit)
                claimed[(hit.start, hit.end)] = True
                taken |= span
        if fuzzy:
            accepted += self._fuzzy(words, taken)
        return accepted

    def _fuzzy(self, words: Sequence[str], taken: set[int]) -> list[Hit]:
        hits = []
        vocabulary = list(self._single_words)
        for i, word in enumerate(words):
            if i in taken or len(word) < FUZZY_MIN_LENGTH:
                continue
            close = [c for c in difflib.get_close_matches(word, vocabulary, n=3, cutoff=FUZZY_RATIO)
                     if c[0] == word[0]][:1]  # people misspell the middle of a word, rarely its first letter
            if close:
                for key, term in self._single_words[close[0]]:
                    hits.append(Hit(key, term.phrase, term.weight * FUZZY_FACTOR, i, i + 1, fuzzy=True,
                                    matched=word))
        return hits

    def candidates(self, hits: Iterable[Hit], boosts: dict[str, float] | None = None) -> list[Candidate]:
        """Score categories. A parent's evidence ("food") supports a child that was also named ("bakery"), and
        the parent then drops out: the child is the more useful answer."""
        scores: dict[str, Candidate] = {}
        seen: set[tuple[str, int]] = set()
        for hit in hits:
            if (hit.node_key, hit.start) in seen or not self._usable(hit.node_key):
                continue
            seen.add((hit.node_key, hit.start))
            c = scores.setdefault(hit.node_key, Candidate(hit.node_key, 0.0))
            c.score += hit.weight
            c.evidence.append(f"{hit.matched} (read as {hit.phrase})" if hit.fuzzy else hit.phrase)
        for key, boost in (boosts or {}).items():
            if self._usable(key):
                c = scores.setdefault(key, Candidate(key, 0.0))
                c.score += boost
        for key in list(scores):
            matched_children = [k for k in scores if key in self.ancestors(k)
                                and not any(k in self.ancestors(j) for j in scores)]
            if matched_children:
                parent = scores.pop(key)
                for child in matched_children:
                    scores[child].score += parent.score
                    scores[child].evidence += parent.evidence
        return sorted(scores.values(), key=lambda c: (-c.score, self.nodes[c.node_key].sort_order))

    def _usable(self, key: str) -> bool:
        node = self.nodes.get(key)
        return bool(node and node.active)

    # --- Name-only guess (discovery listings) -------------------------------------------------------
    def classify_name(self, name: str, hint: str | None = None,
                      description: str | None = None) -> tuple[str | None, str, float]:
        """(category, industry, confidence) from a listing: its category label (`hint`) if it has one, else
        the words of its name. Confidence keeps the scale photographs and copy rely on: 0.95 the listing's
        category is ours exactly, 0.9 its label names one of our terms, 0.6 + 0.1 per matching word in the
        name (broad words count half, at most 0.85), 0.3 nothing matched."""
        if hint:
            key = normalize(hint).replace(" ", "_")
            node = self.nodes.get(key)
            if node and node.active:
                return node.key, node.industry, 0.95
            if key in INDUSTRY_ORDER:
                return self.default_for_industry(key), key, 0.95
            ranked = self.candidates(self.match(hint))
            if ranked:
                best = self.nodes[ranked[0].node_key]
                return best.key, best.industry, 0.9
        hits = self.match(f"{name} {description or ''}")
        per_industry: dict[str, float] = defaultdict(float)
        best_node: dict[str, tuple[float, str]] = {}
        counted: set[tuple[str, int]] = set()
        for hit in hits:
            node = self.nodes.get(hit.node_key)
            if not node or not node.active or (node.industry, hit.start) in counted:
                continue
            counted.add((node.industry, hit.start))
            per_industry[node.industry] += hit.weight
        for c in self.candidates(hits):
            industry = self.nodes[c.node_key].industry
            if industry not in best_node or c.score > best_node[industry][0]:
                best_node[industry] = (c.score, c.node_key)
        if not per_industry:
            return None, "general", 0.3
        order = {k: i for i, k in enumerate(INDUSTRY_ORDER)}
        industry = min(per_industry, key=lambda k: (-per_industry[k], order.get(k, len(order))))
        node_key = best_node.get(industry, (0.0, self.default_for_industry(industry)))[1]
        return node_key, industry, min(0.85, 0.6 + 0.1 * per_industry[industry])

    def default_for_industry(self, industry: str) -> str | None:
        """The first active leaf whose industry this is: how an old record with only an industry key maps in."""
        for node in self.nodes.values():
            if node.active and node.industry == industry and not self.active_children(node.key):
                return node.key
        return None

    # --- Search box ----------------------------------------------------------------------------------
    def search(self, query: str, *, country: str | None = None, language: str | None = None,
               limit: int = 12) -> list[SearchMatch]:
        """Categories for what a seller is typing: whole terms first, then words that start with what they
        typed, then near spellings. Terms of the seller's own country rank a little higher."""
        q = normalize(query)
        if len(q) < 2:
            return []
        best: dict[str, SearchMatch] = {}

        def offer(key: str, matched: str, rank: float) -> None:
            if self._usable(key) and (key not in best or rank > best[key].rank):
                best[key] = SearchMatch(key, matched, rank)

        for node in self.nodes.values():
            labels = [(normalize(node.seller_name), None), (normalize(node.name), None)]
            labels += [(normalize(n), lang) for lang, n in node.names]
            for label, lang in labels:
                if label == q:
                    offer(node.key, label, 100 + (5 if lang and lang == language else 0))
                elif label.startswith(q) or f" {q}" in f" {label}":
                    offer(node.key, label, 60 + len(q) / max(len(label), 1) * 10)
            for term in node.terms:
                local = 3 if country and term.country == country else 0
                if term.phrase == q:
                    offer(node.key, term.phrase, 90 + local + term.weight * 5)
                elif term.phrase.startswith(q) or f" {q}" in f" {term.phrase}":
                    offer(node.key, term.phrase, 50 + local + len(q) / max(len(term.phrase), 1) * 10 + term.weight)
        for c in self.candidates(self.match(q, fuzzy=True)):
            offer(c.node_key, ", ".join(c.evidence), 40 + c.score)
        return sorted(best.values(), key=lambda m: (-m.rank, self.nodes[m.node_key].sort_order))[:limit]


def _variants(phrase: str) -> set[str]:
    """The term and its plain English plural, so "cake" also matches "cakes"."""
    out = {phrase}
    if phrase and not phrase.endswith("s") and phrase[-1].isalpha():
        out.add(f"{phrase}es" if phrase.endswith(("ch", "sh", "x")) else f"{phrase}s")
    return out
