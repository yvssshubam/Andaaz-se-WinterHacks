from andaaz import auth


def test_hash_is_sha256_hex_and_not_the_token():
    token = auth.new_token()
    hashed = auth.hash_token(token)
    assert len(hashed) == 64
    assert token not in hashed
    assert hashed == auth.hash_token(token)


def test_tokens_are_unique_and_long():
    assert auth.new_token() != auth.new_token()
    assert len(auth.new_token()) >= 40


def test_match_and_mismatch():
    token = auth.new_token()
    stored = auth.hash_token(token)
    assert auth.token_matches(token, stored)
    assert not auth.token_matches(token + "x", stored)
    assert not auth.token_matches(None, stored)
    assert not auth.token_matches("", stored)
    assert not auth.token_matches(token, "")
