from cvm.memo import MEMO, render


def test_committed_memo_matches_the_model():
    """docs/MEMO.md is generated from the model; regenerate it with `python -m cvm memo` after changing the model."""
    assert MEMO.read_text(encoding="utf-8") == render()


def test_memo_states_the_headline_figures():
    text = render()
    for s in ["$95.00", "45.3%", "$98.91", "6.57%", "$9.55", "$84.73-$123.87"]:
        assert s in text
