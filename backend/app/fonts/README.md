# Fonts for the offer letter

The offer letter PDF embeds these fonts so that names and addresses in any script render, not
only Latin-1.

| File | Font | Version | Licence |
|---|---|---|---|
| `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf` | DejaVu Sans | 2.37 | Bitstream Vera licence, DejaVu changes public domain ([LICENSE-DejaVu.txt](LICENSE-DejaVu.txt)) |
| `NotoNaskhArabic-Regular.ttf` | Noto Naskh Arabic | 2.021 | SIL Open Font License 1.1 ([LICENSE-NotoNaskhArabic.txt](LICENSE-NotoNaskhArabic.txt)) |

DejaVu Sans is the letter's font. It covers Latin, Greek, Cyrillic and most of the Arabic block,
but not the Urdu letters ہ (U+06C1) and ے (U+06D2), so runs of Arabic-script text (Urdu, Arabic,
Persian) are set in Noto Naskh Arabic instead, which covers them and joins the letters properly.
The fonts are unmodified copies from https://dejavu-fonts.github.io/ and
https://github.com/notofonts/arabic.
