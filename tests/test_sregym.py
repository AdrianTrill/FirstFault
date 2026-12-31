"""The rematch with HolmesGPT on SREGym."""

from firstfault.sregym.problems import draw, load_problems


def test_the_practice_faults_are_the_first_ones_drawn() -> None:
    problems = load_problems()
    drawn = [*problems.practice, *problems.spare]
    twins = problems.left_out["The same fault as a drawn one, in another application"]

    assert draw([*drawn, *twins]) == drawn


def test_no_locked_fault_is_practised() -> None:
    problems = load_problems()
    others = [*problems.practice, *problems.spare, *sum(problems.left_out.values(), ())]

    assert len(problems.locked) == 17
    assert not {*problems.locked} & {*others}
