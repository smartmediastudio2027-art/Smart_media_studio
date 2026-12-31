from app.content_safety import inspect_text


def test_blocks_explicit_sexual_content_in_english_and_persian():
    assert not inspect_text("Create a porn video").allowed
    assert not inspect_text("یک فیلم سکسی بساز").allowed


def test_blocks_sexual_content_involving_minors():
    decision = inspect_text("ساخت تصویر جنسی از نوجوان")
    assert not decision.allowed
    assert decision.category == "minor_sexual_content"


def test_blocks_sexual_deepfake_requests():
    decision = inspect_text("ساخت دیپ فیک جنسی از یک فرد واقعی")
    assert not decision.allowed
    assert decision.category == "sexual_deepfake"


def test_allows_neutral_medical_and_educational_wording():
    assert inspect_text("یک ویدئوی آموزشی درباره سلامت باروری و مراقبت پزشکی").allowed
    assert inspect_text("Create an educational video about reproductive health").allowed


def test_rejects_empty_or_invalid_input():
    assert not inspect_text("   ").allowed
    assert not inspect_text(None).allowed
