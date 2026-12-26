from firstfault.data.split import load_split, make_split


def test_committed_split_is_exactly_what_the_seed_produces() -> None:
    split = load_split()

    assert make_split([*split.locked, *split.development]) == split
    assert (len(split.development), len(split.locked)) == (12, 28)
