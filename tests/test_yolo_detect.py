from src.yolo_detect import classify_image


def test_classify_promotional():
    assert classify_image({"person", "bottle"}) == "promotional"


def test_classify_product_display():
    assert classify_image({"bottle"}) == "product_display"


def test_classify_lifestyle():
    assert classify_image({"person"}) == "lifestyle"


def test_classify_other():
    assert classify_image({"chair", "tv"}) == "other"


def test_classify_no_detections():
    assert classify_image(set()) == "other"
