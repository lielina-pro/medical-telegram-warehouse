"""
Task 3 — YOLOv8 object detection on scraped Telegram images.

Scans data/raw/images/<channel>/<message_id>.jpg, runs YOLOv8n detection on
each image, classifies the image (promotional / product_display / lifestyle
/ other) based on which object types were found, and writes one row per
detected object to a CSV file.

NOTE ON THE CLASSIFICATION SCHEME: YOLOv8n is trained on COCO, which has no
pharmacy/cosmetics-specific classes. "Product" presence is therefore
approximated using COCO classes that resemble packaged goods (bottle, cup,
vase, wine glass). This is a known limitation of general-purpose pretrained
models on domain-specific imagery — see the analysis in the report.

Run with: python -m src.yolo_detect
"""

import csv
import logging
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "data" / "raw" / "images"
OUTPUT_DIR = BASE_DIR / "data" / "processed"
OUTPUT_CSV = OUTPUT_DIR / "yolo_detections.csv"
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "yolo_detect.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("yolo_detect")

# COCO classes used as a stand-in for "product packaging" in this domain.
PRODUCT_CLASSES = {"bottle", "cup", "vase", "wine glass"}
PERSON_CLASS = "person"
CONFIDENCE_THRESHOLD = 0.25


def classify_image(detected_classes: set) -> str:
    """Apply the promotional / product_display / lifestyle / other scheme."""
    has_person = PERSON_CLASS in detected_classes
    has_product = bool(detected_classes & PRODUCT_CLASSES)

    if has_person and has_product:
        return "promotional"
    if has_product and not has_person:
        return "product_display"
    if has_person and not has_product:
        return "lifestyle"
    return "other"


def find_images():
    return sorted(IMAGES_DIR.glob("*/*.jpg"))


def main():
    image_paths = find_images()
    if not image_paths:
        logger.warning("No images found under %s — run the scraper first.", IMAGES_DIR)
        return

    from ultralytics import YOLO  # imported here so this module stays testable without torch installed

    # PyTorch 2.6+ defaults torch.load(weights_only=True), which some
    # ultralytics releases don't yet fully accommodate for the official
    # yolov8n.pt checkpoint, causing an UnpicklingError. The checkpoint is
    # downloaded directly from ultralytics' own GitHub releases (a trusted
    # source — the same URL the error message itself points to), so it's
    # safe to force weights_only=False for this one load.
    import torch
    _original_torch_load = torch.load

    def _patched_torch_load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _original_torch_load(*args, **kwargs)

    torch.load = _patched_torch_load

    logger.info("Loading YOLOv8n model (yolov8n.pt)...")
    model = YOLO("yolov8n.pt")
    torch.load = _original_torch_load  # restore the safer default immediately after

    rows = []
    images_processed = 0
    detections_found = 0

    for image_path in image_paths:
        channel_name = image_path.parent.name

        try:
            message_id = int(image_path.stem)
        except ValueError:
            logger.warning("Skipping unexpected filename: %s", image_path)
            continue

        try:
            results = model(str(image_path), conf=CONFIDENCE_THRESHOLD, verbose=False)
        except Exception as e:
            logger.error("Detection failed for %s: %s", image_path, e)
            continue

        result = results[0]
        detected = []
        for box in result.boxes:
            cls_id = int(box.cls[0])
            cls_name = model.names[cls_id]
            confidence = float(box.conf[0])
            detected.append((cls_name, confidence))

        detected_classes = {cls_name for cls_name, _ in detected}
        image_category = classify_image(detected_classes)
        relative_image_path = str(image_path.relative_to(BASE_DIR))

        if detected:
            for cls_name, confidence in detected:
                rows.append({
                    "message_id": message_id,
                    "channel_name": channel_name,
                    "image_path": relative_image_path,
                    "detected_class": cls_name,
                    "confidence_score": round(confidence, 4),
                    "image_category": image_category,
                })
            detections_found += len(detected)
        else:
            rows.append({
                "message_id": message_id,
                "channel_name": channel_name,
                "image_path": relative_image_path,
                "detected_class": "none",
                "confidence_score": 0.0,
                "image_category": image_category,
            })

        images_processed += 1
        if images_processed % 50 == 0:
            logger.info("Processed %d/%d images...", images_processed, len(image_paths))

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "message_id", "channel_name", "image_path",
            "detected_class", "confidence_score", "image_category",
        ])
        writer.writeheader()
        writer.writerows(rows)

    logger.info(
        "Done. %d images processed, %d object detections found, %d rows written to %s.",
        images_processed, detections_found, len(rows), OUTPUT_CSV,
    )


if __name__ == "__main__":
    main()
