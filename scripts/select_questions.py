"""Find an exact minimum set of exercises for a reviewed question-to-topic map."""

import argparse
import json
from functools import lru_cache
from pathlib import Path


def _ids(values, field):
    if not isinstance(values, list) or not values or not all(
        isinstance(v, str) and v.strip() for v in values
    ):
        raise ValueError(f"{field} must be a nonempty list of nonblank strings")
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate ID in {field}")
    return values


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def select(data):
    if not isinstance(data, dict) or not isinstance(data.get("questions"), dict):
        raise ValueError("expected points and a questions object")
    points = _ids(data.get("points"), "points")
    questions = data["questions"]
    by_point = {p: [] for p in points}
    names, covers = [], []
    seen = set()
    for name, items in questions.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("blank question ID")
        topics = frozenset(_ids(items, name))
        if topics in seen:  # Same coverage: retain the earlier editorial choice.
            continue
        seen.add(topics)
        for p in topics:
            if p not in by_point:
                raise ValueError(f"unknown point {p} in {name}")
            by_point[p].append(len(names))
        names.append(name)
        covers.append(topics)

    missing = [p for p in points if not by_point[p]]
    if missing:
        return {"uncovered": missing, "minimum": None, "selected": []}

    # Independent components have additive optima. Keep cross-section questions intact.
    remaining = set(points)
    chosen = []
    for start in points:
        if start not in remaining:
            continue
        todo = [start]
        component = set()
        while todo:
            p = todo.pop()
            if p not in remaining:
                continue
            remaining.remove(p)
            component.add(p)
            for i in by_point[p]:
                todo.extend(covers[i] & remaining)
        chosen.extend(_solve(component, by_point, covers))

    ids = [names[i] for i in sorted(chosen)]
    return {"uncovered": [], "minimum": len(ids), "selected": ids}


def _solve(component, by_point, covers):
    @lru_cache(maxsize=None)
    def solve(left):
        if not left:
            return ()
        # Every feasible cover must include a question testing the rarest point.
        pivot = min(left, key=lambda p: (len(by_point[p]), p))
        best = None
        for i in by_point[pivot]:
            rest = left - covers[i]
            if not rest:
                return (i,)
            option = tuple(sorted((i,) + solve(rest)))
            if best is None or (len(option), option) < (len(best), best):
                best = option
        return best

    result = solve(frozenset(component))
    solve.cache_clear()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mapping", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.mapping.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
        result = select(data)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["uncovered"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
