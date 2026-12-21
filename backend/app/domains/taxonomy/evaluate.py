"""Measure the classifier against labeled descriptions (classification_examples.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.domains.taxonomy.classifier import ClassificationEngine, ClassificationInput

EXAMPLES_PATH = Path(__file__).with_name("classification_examples.json")


def load_examples(path: Path = EXAMPLES_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["examples"]


def evaluate(engine: ClassificationEngine, examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Top-1 and top-3 accuracy on the labeled categories, and whether vague descriptions got the right
    question rather than a guess. Also how often a high-confidence answer was wrong: that is the number the
    `classification_high_confidence` setting trades against how often sellers are asked to choose."""
    labeled = [e for e in examples if e.get("expect")]
    vague = [e for e in examples if e.get("ask")]
    top1 = top3 = high = high_wrong = asked = 0
    failures = []
    for example in labeled:
        r = engine.classify(ClassificationInput(description=example["text"], country=example.get("country", "PH")))
        shown = [r.primary, *r.secondary, *r.alternatives][:4]
        top1 += r.primary == example["expect"]
        top3 += example["expect"] in shown
        if r.tier == "high":
            high += 1
            high_wrong += r.primary != example["expect"]
        if r.primary != example["expect"]:
            failures.append({"text": example["text"], "expected": example["expect"], "got": r.primary,
                             "tier": r.tier, "shown": shown})
    for example in vague:
        r = engine.classify(ClassificationInput(description=example["text"], country=example.get("country", "PH")))
        ok = r.question is not None and r.question.key == example["ask"] and r.tier != "high"
        asked += ok
        if not ok:
            failures.append({"text": example["text"], "expected_question": example["ask"],
                             "got": r.question.key if r.question else None, "tier": r.tier})
    n = len(labeled) or 1
    return {
        "labeled": len(labeled), "top1": top1 / n, "top3": top3 / n,
        "high_confidence": high, "high_confidence_wrong": high_wrong,
        "vague": len(vague), "asked_right_question": asked / (len(vague) or 1),
        "failures": failures,
    }
