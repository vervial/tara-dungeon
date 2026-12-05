"""Versioned public guide, loaded once so a run sees immutable text."""

import hashlib
from pathlib import Path

GUIDE_PATH = Path(__file__).with_name("dungeon-guide.txt")
GUIDE_TEXT = GUIDE_PATH.read_text(encoding="utf-8")
GUIDE_SHA256 = hashlib.sha256(GUIDE_TEXT.encode()).hexdigest()
GUIDE_VERSION = "1.0"


# A separate public guide keeps historical protocols byte-for-byte stable.
FILES_V3_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v3.txt").read_text(encoding="utf-8")
)
FILES_V3_GUIDE_SHA256 = hashlib.sha256(FILES_V3_GUIDE_TEXT.encode()).hexdigest()

FILES_V4_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v4.txt").read_text(encoding="utf-8")
)
FILES_V4_GUIDE_SHA256 = hashlib.sha256(FILES_V4_GUIDE_TEXT.encode()).hexdigest()

FILES_V5_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v5.txt").read_text(encoding="utf-8")
)
FILES_V5_GUIDE_SHA256 = hashlib.sha256(FILES_V5_GUIDE_TEXT.encode()).hexdigest()

FILES_V6_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v6.txt").read_text(encoding="utf-8")
)
FILES_V6_GUIDE_SHA256 = hashlib.sha256(FILES_V6_GUIDE_TEXT.encode()).hexdigest()

FILES_V7_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v7.txt").read_text(encoding="utf-8")
)
FILES_V7_GUIDE_SHA256 = hashlib.sha256(FILES_V7_GUIDE_TEXT.encode()).hexdigest()

FILES_V8_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v8.txt").read_text(encoding="utf-8")
)
FILES_V8_GUIDE_SHA256 = hashlib.sha256(FILES_V8_GUIDE_TEXT.encode()).hexdigest()

FILES_V9_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v9.txt").read_text(encoding="utf-8")
)
FILES_V9_GUIDE_SHA256 = hashlib.sha256(FILES_V9_GUIDE_TEXT.encode()).hexdigest()

FILES_V10_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v10.txt").read_text(encoding="utf-8")
)
FILES_V10_GUIDE_SHA256 = hashlib.sha256(FILES_V10_GUIDE_TEXT.encode()).hexdigest()

FILES_V11_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v11.txt").read_text(encoding="utf-8")
)
FILES_V11_GUIDE_SHA256 = hashlib.sha256(FILES_V11_GUIDE_TEXT.encode()).hexdigest()

FILES_V12_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v12.txt").read_text(encoding="utf-8")
)
FILES_V12_GUIDE_SHA256 = hashlib.sha256(FILES_V12_GUIDE_TEXT.encode()).hexdigest()

FILES_V13_GUIDE_TEXT = (
    Path(__file__).with_name("dungeon-guide-files-v13.txt").read_text(encoding="utf-8")
)
FILES_V13_GUIDE_SHA256 = hashlib.sha256(FILES_V13_GUIDE_TEXT.encode()).hexdigest()
