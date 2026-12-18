from app.api.pagination import page_items


def test_first_page():
    assert page_items(list(range(20)), 1, 5) == [0, 1, 2, 3, 4]
