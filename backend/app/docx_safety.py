"""Refuse uploaded Word files that carry active or remote content (OWASP A03, A08).

A .docx is a zip of XML parts. A CV needs text, styles, images and hyperlinks; nothing else a
Word file can carry is accepted:

* macros (a vbaProject part, or a macro-enabled content type): a .docm renamed to .docx;
* ActiveX controls and embedded OLE objects (another program's file inside the CV);
* external relationships other than hyperlinks: a remote template or frame is fetched by Word
  when the recruiter opens the file ("template injection"), which leaks their address and can
  deliver an exploit;
* DTDs and entity declarations in any XML part (entity expansion and external entities);
* zip bombs: too many parts, too much uncompressed data, or an extreme compression ratio.

The checks read only the zip directory and the small XML parts; nothing is executed.
"""

import io
import re
import zipfile

MAX_PARTS = 1000
MAX_UNCOMPRESSED = 60 * 1024 * 1024
MAX_RATIO = 120
MAX_XML_PART = 15 * 1024 * 1024

DOCX_MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_MACRO_TYPES = re.compile(rb"macroEnabled|vbaProject|ms-office\.activeX|oleObject", re.IGNORECASE)
_DTD = re.compile(rb"<!DOCTYPE|<!ENTITY", re.IGNORECASE)
_EXTERNAL_REL = re.compile(
    rb"<Relationship\b[^>]*TargetMode\s*=\s*\"External\"[^>]*>", re.IGNORECASE
)
_REL_TYPE = re.compile(rb"Type\s*=\s*\"([^\"]+)\"", re.IGNORECASE)
_ALLOWED_EXTERNAL = (b"/hyperlink",)
_FORBIDDEN_PARTS = re.compile(
    r"(?i)(?:^|/)(?:vbaProject\.bin|vbaData\.xml|activeX\d*\.(?:xml|bin)|oleObject\d*\.bin)$"
    r"|(?i:^word/embeddings/.+\.(?:bin|docm|xlsm|pptm|exe|dll|js|vbs|ps1|bat|cmd))$"
)


class UnsafeDocx(ValueError):
    """The upload is refused; the message is safe to show the candidate."""


def is_docx(content: bytes) -> bool:
    """A zip whose content types declare a Word main document."""
    if not content.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            types = archive.read("[Content_Types].xml")
    except (zipfile.BadZipFile, KeyError, RuntimeError, ValueError):
        return False
    return DOCX_MAIN.encode() in types or b"wordprocessingml" in types


def check_docx(content: bytes) -> None:
    """Raise UnsafeDocx when the Word file must not be stored."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise UnsafeDocx("The Word file is damaged and cannot be read") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_PARTS:
            raise UnsafeDocx("The Word file has too many parts")
        total = 0
        for info in infos:
            if info.flag_bits & 0x1:
                raise UnsafeDocx("Password-protected Word files are not accepted")
            total += info.file_size
            if total > MAX_UNCOMPRESSED:
                raise UnsafeDocx("The Word file is too large once unpacked")
            if (
                info.compress_size
                and info.file_size / info.compress_size > MAX_RATIO
                and (info.file_size > 1024 * 1024)
            ):
                raise UnsafeDocx("The Word file is compressed in an unsafe way")
            if _FORBIDDEN_PARTS.search(info.filename):
                raise UnsafeDocx("Word files with macros or embedded objects are not accepted")
            if ".." in info.filename.split("/") or info.filename.startswith("/"):
                raise UnsafeDocx("The Word file is damaged and cannot be read")
        names = {info.filename for info in infos}
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            raise UnsafeDocx("CV must be a PDF or a Word (.docx) file")
        types = archive.read("[Content_Types].xml")
        if _MACRO_TYPES.search(types):
            raise UnsafeDocx("Word files with macros or embedded objects are not accepted")
        for info in infos:
            if not info.filename.lower().endswith((".xml", ".rels")):
                continue
            if info.file_size > MAX_XML_PART:
                raise UnsafeDocx("The Word file is too large once unpacked")
            data = archive.read(info.filename)
            if _DTD.search(data):
                raise UnsafeDocx("The Word file contains a document type declaration")
            if info.filename.endswith(".rels"):
                for relationship in _EXTERNAL_REL.findall(data):
                    kind = _REL_TYPE.search(relationship)
                    if not kind or not kind.group(1).endswith(_ALLOWED_EXTERNAL):
                        raise UnsafeDocx(
                            "Word files that load a remote template or other outside content "
                            "are not accepted"
                        )
