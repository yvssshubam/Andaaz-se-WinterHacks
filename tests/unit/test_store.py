from andaaz import store


def test_padding_widths():
    assert store.part_sk(1) == "PART#01"
    assert store.line_sk(2) == "LINE#0002"
    assert store.clip_sk(3) == "CLIP#003"
    assert store.question_sk(4) == "QUESTION#004"
    assert store.phase_sk(2) == "PHASE#02"
    assert store.step_sk(12) == "STEP#012"


def test_sort_order_is_numeric_as_text():
    lines = [store.line_sk(n) for n in (10, 2, 1, 100, 9)]
    assert sorted(lines) == [store.line_sk(n) for n in (1, 2, 9, 10, 100)]
    parts = [store.part_sk(n) for n in (10, 2, 1)]
    assert sorted(parts) == [store.part_sk(1), store.part_sk(2), store.part_sk(10)]


def test_negative_number_rejected():
    import pytest

    with pytest.raises(ValueError):
        store.line_sk(-1)


def test_raw_part_key():
    assert store.raw_part_key("abc", 3) == "raw/abc/part-03.webm"


def test_partition_keys():
    assert store.recipe_pk("r1") == "RECIPE#r1"
    assert store.cook_pk("c1") == "COOK#c1"
    assert store.vessel_sk("A") == "VESSEL#A"
