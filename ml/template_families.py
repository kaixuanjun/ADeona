r"""Aggregate all synthetic template families (v2 generator).

Every family is a semantic pattern with several independent phrasings.  Splits
are made per *template* inside each family, so train/val/test share the same
patterns (like real held-out messages should) while never sharing a literal
template.
"""
from __future__ import annotations

from template_bank import VERTICALS

FAMILIES: list[dict] = []
_seen: set[str] = set()


def add(category: str, label: int, name: str, templates: list[str], verticals, weight: float = 1.0) -> None:
    fam_id = f"{category}__{name}"
    if fam_id in _seen:
        raise ValueError(f"duplicate family {fam_id}")
    _seen.add(fam_id)
    for v in verticals:
        if v not in VERTICALS:
            raise ValueError(f"family {fam_id}: unknown vertical {v!r}")
    for t in templates:
        if not isinstance(t, str) or not t.strip():
            raise ValueError(f"family {fam_id}: bad template {t!r}")
    FAMILIES.append({
        "family": fam_id,
        "category": category,
        "label": int(label),
        "name": name,
        "templates": list(templates),
        "verticals": tuple(verticals),
        "weight": float(weight),
    })


import tpl_ads  # noqa: E402
import tpl_normal  # noqa: E402

tpl_ads.register(add)
tpl_normal.register(add)

# English transactional / conversational families defined inside their host
# modules are regrouped under the `english_normal` category for reporting.
for _f in FAMILIES:
    if _f["label"] == 0 and _f["name"].endswith("_english"):
        _f["category"] = "english_normal"
        _f["family"] = f"english_normal__{_f['name']}"


def summary() -> dict:
    from collections import Counter
    by_cat = Counter()
    by_label = Counter()
    n_tpl = 0
    for f in FAMILIES:
        by_cat[f["category"]] += 1
        by_label[f["label"]] += 1
        n_tpl += len(f["templates"])
    return {"families": len(FAMILIES), "templates": n_tpl,
            "byCategory": dict(sorted(by_cat.items())), "byLabel": dict(sorted(by_label.items()))}


if __name__ == "__main__":
    import json
    print(json.dumps(summary(), ensure_ascii=False, indent=2))
