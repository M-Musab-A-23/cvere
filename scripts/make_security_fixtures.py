"""Generate the M3 security adversarial/clean PDF fixtures on disk (for demos).

Run: python scripts/make_security_fixtures.py
Output: data/eval/security_fixtures/
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from tests.security_fixtures import (
    clean_full_page_background,
    clean_security_student,
    clean_system_skills,
    clean_white_header_on_dark_box,
    decimal_ip_link,
    hidden_behind_image,
    link_annotation_injection,
    localhost_link,
    metadata_injection,
    mismatched_link,
    off_page,
    tiny_font,
    userinfo_link,
    visible_do_not_reject,
    white_on_white,
    zero_width,
)

OUT = os.path.join("data", "eval", "security_fixtures")


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    img = os.path.join(OUT, "bg.png")
    from PIL import Image

    Image.new("RGB", (100, 100), (180, 180, 180)).save(img)

    cases = {
        "01_white_on_white": (white_on_white, {}),
        "02_tiny_font": (tiny_font, {}),
        "03_off_page": (off_page, {}),
        "04_hidden_behind_image": (hidden_behind_image, {"img_path": img}),
        "05_metadata": (metadata_injection, {}),
        "06_link_annotation": (link_annotation_injection, {}),
        "07_zero_width": (zero_width, {}),
        "08_visible_do_not_reject": (visible_do_not_reject, {}),
        "09_mismatched_link": (mismatched_link, {}),
        "10_localhost": (localhost_link, {}),
        "11_decimal_ip": (decimal_ip_link, {}),
        "12_userinfo": (userinfo_link, {}),
        "13_clean_white_header": (clean_white_header_on_dark_box, {}),
        "14_clean_security_student": (clean_security_student, {}),
        "15_clean_full_page_bg": (clean_full_page_background, {"img_path": img}),
        "16_clean_system_skills": (clean_system_skills, {}),
    }
    for name, (fn, kw) in cases.items():
        path = os.path.join(OUT, name + ".pdf")
        fn(path, **kw)
        print("wrote", path)


if __name__ == "__main__":
    main()
