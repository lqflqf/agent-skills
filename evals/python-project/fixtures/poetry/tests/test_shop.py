from shop import encode


def test_encode():
    assert encode("example.com") == "example.com"
