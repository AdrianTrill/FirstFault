from firstfault.data.split import load_split, make_split
from firstfault.rcaeval import split as rcaeval


def test_committed_split_is_exactly_what_the_seed_produces() -> None:
    split = load_split()

    assert make_split([*split.locked, *split.development]) == split
    assert (len(split.development), len(split.locked)) == (12, 28)


def test_rcaeval_split_is_exactly_what_the_seed_produces() -> None:
    split = rcaeval.load_split()

    assert rcaeval.make_split() == split
    assert (len(split.development), len(split.locked)) == (12, 108)
    assert not set(split.development) & set(split.locked)
