"""Conservative screens over supplied evidence references, without external I/O."""

from collections import defaultdict
from graphlib import CycleError, TopologicalSorter

from .status import Availability as A
from .status import Unavailable, require


def screen(c, target_key, inverse):
    """Follow declared edges in both the candidate and target histories.

    Reused source labels conservatively pool all parent edges. Unknown external
    nodes end traversal. No graph outcome is a claim of independence.
    """
    inputs = c.doc["inputs"]
    keys = tuple(c.used)
    explicit = c.has(target_key)
    c.qualifiers["validation_screen"] = "not_requested"
    if explicit:
        c.qualifiers["validation_screen"] = "pending"
        target = c.read(target_key)
    parents = defaultdict(set)
    by_id = defaultdict(list)
    for key, item in inputs.items():
        src = item["source"]
        by_id[src].append(key)
        parents[src].update(item.get("ancestors", ()))

    def closure(roots):
        todo = list(roots)
        seen = set()
        while todo:
            node = todo.pop()
            if node not in seen:
                seen.add(node)
                todo.extend(parents[node])
        return seen

    candidate = closure(inputs[k]["source"] for k in keys)
    references = set()
    if explicit:
        references = closure([target, *inputs[target_key].get("ancestors", ())])
        if candidate & references:
            c.qualifiers["validation_screen"] = "overlap"
            raise Unavailable("circular_validation", A.INVALID)
    relevant = candidate | references
    try:
        TopologicalSorter({s: parents[s] for s in relevant}).prepare()
    except CycleError as exc:
        c.qualifiers["validation_screen"] = "cycle"
        raise Unavailable("cyclic_ancestry", A.INVALID) from exc

    if inverse in inputs and inputs[inverse]["source"] in candidate:
        c.limitations.add("inverse_reconstruction")
        if explicit:
            c.qualifiers["validation_screen"] = "inverse_overlap"
            raise Unavailable("circular_validation", A.INVALID)
        c.qualifiers["validation_screen"] = "algebra_only"

    if not explicit:
        return
    c.limitations.add("independence_unverified")
    c.qualifiers["validation_screen"] = "incomplete"
    require(
        inputs[target_key]["verification"] == "verified", "unverified_target", A.BLOCKED
    )
    declaration = inputs[target_key]
    require(
        declaration["origin"] != "derived" or declaration.get("ancestors"),
        "missing_ancestry",
        A.BLOCKED,
    )
    for src in sorted(relevant):
        for key in sorted(by_id[src]):
            row = c.track(key)
            require(row["verification"] == "verified", "unverified_ancestry", A.BLOCKED)
            require(
                row["origin"] != "derived" or row.get("ancestors"),
                "missing_ancestry",
                A.BLOCKED,
            )
    c.qualifiers["validation_screen"] = "no_declared_overlap"
    c.warn("Ancestry screen only. Independent validation is not performed.")
