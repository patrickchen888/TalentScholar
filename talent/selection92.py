"""Small standalone helpers. See docs/INTEGRATION-092.md for origins."""
from collections.abc import Mapping

# Copyright (c) 2025 Lakshya A Agrawal and the GEPA contributors
# https://github.com/gepa-ai/gepa


def remove_dominated_programs(program_at_pareto_front_valset, scores=None):
    program_fronts = {}
    remaining_counts = {}
    for key, front in program_at_pareto_front_valset.items():
        remaining_counts[key] = len(front)
        for p in front:
            program_fronts.setdefault(p, []).append(key)

    dominated = set()
    programs = list(program_fronts)

    if scores is None:
        scores = dict.fromkeys(programs, 1)

    programs = sorted(programs, key=lambda x: scores[x], reverse=False)

    # A program is removable while every front it covers has another survivor.
    # Once it is the sole survivor of a front, later removals cannot make it
    # removable again, so a single pass preserves the repeated-scan policy.
    for y in programs:
        fronts = program_fronts[y]
        if all(remaining_counts[key] > 1 for key in fronts):
            dominated.add(y)
            for key in fronts:
                remaining_counts[key] -= 1

    dominators = {p for p in programs if p not in dominated}
    new_program_at_pareto_front_valset = {}
    for val_id, front in program_at_pareto_front_valset.items():
        survivors = {prog_idx for prog_idx in front if prog_idx in dominators}
        assert survivors or not front
        new_program_at_pareto_front_valset[val_id] = survivors

    return new_program_at_pareto_front_valset


def find_dominator_programs(pareto_front_programs, train_val_weighted_agg_scores_for_all_programs):
    train_val_pareto_front_programs = pareto_front_programs
    new_program_at_pareto_front_valset = remove_dominated_programs(
        train_val_pareto_front_programs, scores=train_val_weighted_agg_scores_for_all_programs
    )
    uniq_progs = []
    for front in new_program_at_pareto_front_valset.values():
        uniq_progs.extend(front)
    uniq_progs = set(uniq_progs)
    return list(uniq_progs)


# Reef, Apache-2.0. Text overlay only, remaining harness and SDK omitted.
def with_texts(served: Mapping[str, str], texts: Mapping[str, str]) -> dict[str, str]:
    """The harness ``served`` with ``texts`` in place of its own. A path that it does not hold is left out: GEPA
    rewrites files and adds none."""
    return {path: texts.get(path, text) for path, text in served.items()}
