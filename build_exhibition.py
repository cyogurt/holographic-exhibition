from __future__ import annotations
import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

HIDDEN_WORKS = ["2026-001"]

BASE_DIR = Path(__file__).resolve().parent
WORKS_DIR = BASE_DIR / "works"
INDEX_FILE = BASE_DIR / "index.html"
PHILOSOPHY_FILE = BASE_DIR / "philosophy.html"
IPFS_FILE = BASE_DIR / "ipfs.html"
RIGHTS_MD_FILE = BASE_DIR / "RIGHTS_AND_USAGE.md"
RIGHTS_HTML_FILE = BASE_DIR / "rights.html"

AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".flac", ".ogg", ".aac"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def parse_simple_yaml(text: str) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    current_section: Optional[str] = None
    multiline_key: Optional[str] = None
    multiline_buf: List[str] = []

    def flush_multiline() -> None:
        nonlocal multiline_key, multiline_buf
        if multiline_key is not None:
            joined = " ".join(line.strip() for line in multiline_buf if line.strip())
            if current_section and isinstance(data.get(current_section), dict):
                data[current_section][multiline_key] = joined
            else:
                data[multiline_key] = joined
            multiline_key = None
            multiline_buf = []

    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            if multiline_key is not None:
                multiline_buf.append("")
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if multiline_key is not None and indent >= 2 and not re.match(r"^[a-zA-Z0-9_-]+\s*:", stripped):
            multiline_buf.append(stripped)
            continue
        else:
            flush_multiline()

        if indent == 0:
            current_section = None
            if ":" in stripped:
                key, val = stripped.split(":", 1)
                key = key.strip()
                val = val.strip()
                if val in ("", ">", "|"):
                    if val in (">", "|"):
                        multiline_key = key
                        multiline_buf = []
                    else:
                        data[key] = {}
                        current_section = key
                else:
                    data[key] = strip_quotes(val)
        else:
            if stripped.startswith("- "):
                item = strip_quotes(stripped[2:].strip())
                if current_section:
                    if not isinstance(data.get(current_section), list):
                        data[current_section] = []
                    data[current_section].append(item)
                continue

            if ":" in stripped:
                key, val = stripped.split(":", 1)
                key = key.strip()
                val = val.strip()
                if val in (">", "|"):
                    multiline_key = key
                    multiline_buf = []
                elif val == "":
                    if current_section and isinstance(data.get(current_section), dict):
                        data[current_section][key] = ""
                else:
                    cleaned = strip_quotes(val)
                    if current_section and isinstance(data.get(current_section), dict):
                        data[current_section][key] = cleaned
                    else:
                        data[key] = cleaned

    flush_multiline()
    return data


def strip_quotes(val: str) -> str:
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    return val


def get_field(meta: Dict[str, Any], *keys: str) -> str:
    anchor = meta.get("anchor") if isinstance(meta.get("anchor"), dict) else {}
    medium = meta.get("medium_and_materials") if isinstance(meta.get("medium_and_materials"), dict) else {}
    ipfs_sec = meta.get("ipfs_encapsulation") if isinstance(meta.get("ipfs_encapsulation"), dict) else {}
    for k in keys:
        for sub in (anchor, medium, ipfs_sec):
            if isinstance(sub, dict) and k in sub and sub[k] not in ("", None):
                return str(sub[k])
        if k in meta and meta[k] not in ("", None) and not isinstance(meta[k], (dict, list)):
            return str(meta[k])
    return ""


def extract_excerpt(readme_path: Optional[Path]) -> List[str]:
    if not readme_path or not readme_path.exists():
        return []
    content = readme_path.read_text(encoding="utf-8")
    match = re.search(
        r"<!--\s*EXHIBITION_EXCERPT_START\s*-->(.*?)<!--\s*EXHIBITION_EXCERPT_END\s*-->",
        content,
        re.DOTALL,
    )
    if not match:
        return []
    block = match.group(1).strip()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", block) if p.strip()]
    return paragraphs


def find_media_file(work_folder: Path) -> Optional[Path]:
    for item in sorted(work_folder.iterdir()):
        if item.is_file():
            ext = item.suffix.lower()
            if ext in AUDIO_EXTS or ext in IMAGE_EXTS:
                return item
    return None


def format_inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        escaped,
    )
    escaped = re.sub(
        r"\[([^\]]+)\]\(([^\s)]+)\)",
        r'<a href="\2">\1</a>',
        escaped,
    )
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    return escaped


def render_markdown_to_html(md_text: str) -> str:
    lines = md_text.splitlines()
    blocks: List[str] = []
    para_buf: List[str] = []
    list_buf: List[str] = []

    def flush_para() -> None:
        nonlocal para_buf
        if para_buf:
            joined = " ".join(para_buf)
            blocks.append(f"      <p>{format_inline_md(joined)}</p>")
            para_buf = []

    def flush_list() -> None:
        nonlocal list_buf
        if list_buf:
            items = "\n".join(f"        <li>{format_inline_md(item)}</li>" for item in list_buf)
            blocks.append(f"      <ul class=\"param-list\">\n{items}\n      </ul>")
            list_buf = []

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_para()
            flush_list()
            continue

        if re.match(r"^-{3,}$", line):
            flush_para()
            flush_list()
            blocks.append("      <hr>")
            continue

        h_match = re.match(r"^(#{1,4})\s+(.*)$", line)
        if h_match:
            flush_para()
            flush_list()
            level = min(len(h_match.group(1)) + 1, 4)
            blocks.append(f"      <h{level}>{format_inline_md(h_match.group(2))}</h{level}>")
            continue

        li_match = re.match(r"^[-*]\s+(.*)$", line)
        if li_match:
            flush_para()
            list_buf.append(li_match.group(1))
            continue

        flush_list()
        para_buf.append(line)

    flush_para()
    flush_list()
    return "\n".join(blocks)


def sync_static_nav_links() -> None:
    """Ensure static root HTML pages (philosophy.html, ipfs.html) point Rights & Usage to rights.html."""
    for static_file in (PHILOSOPHY_FILE, IPFS_FILE):
        if not static_file.exists():
            continue
        content = static_file.read_text(encoding="utf-8")
        updated = re.sub(
            r'<a\s+href="RIGHTS_AND_USAGE\.md"([^>]*)>[^<]*</a>',
            r'<a href="rights.html"\1>Rights &amp; Usage</a>',
            content,
            flags=re.IGNORECASE,
        )
        updated = re.sub(
            r'<a\s+href="rights\.html"([^>]*)>\s*Rights\s*</a>',
            r'<a href="rights.html"\1>Rights &amp; Usage</a>',
            updated,
            flags=re.IGNORECASE,
        )
        if updated != content:
            static_file.write_text(updated, encoding="utf-8")


def build_rights_page() -> None:
    if RIGHTS_MD_FILE.exists():
        raw_md = RIGHTS_MD_FILE.read_text(encoding="utf-8")
        raw_md = re.sub(r"^#\s+.*\n+", "", raw_md, count=1)
        body_html = render_markdown_to_html(raw_md)
    else:
        body_html = """      <h2>1. Copyright &amp; Ownership</h2>
      <p>&copy; 2026 MSSC. All Rights Reserved. All texts, lossless audio recordings, visual scans, metadata, and archival structures in this Holographic Exhibition are original works protected under international copyright law.</p>
      <h2>2. Permitted Fair, Curatorial &amp; Academic Access</h2>
      <ul class="param-list">
        <li><strong>Viewing &amp; Listening:</strong> Direct personal viewing, listening, and verification via web or IPFS CIDs.</li>
        <li><strong>Curatorial &amp; Press Review:</strong> Excerpts and low-resolution previews for critical review, exhibition curation, or journalistic coverage with clear attribution to MSSC and link to the original work.</li>
        <li><strong>Academic &amp; Educational Citation:</strong> Citation and non-commercial classroom or scholarly analysis under standard fair use / artistic common practice with proper archival attribution.</li>
      </ul>
      <h2>3. Prohibited Uses</h2>
      <ul class="param-list">
        <li><strong>No AI Training or Automated Scraping:</strong> Strictly prohibited from dataset ingestion, model training, fine-tuning, or automated scraping (<code>noai</code>, <code>noimageai</code>).</li>
        <li><strong>No Commercial Exploitation:</strong> No unauthorized commercial reproduction, licensing, merchandise, or paid distribution.</li>
        <li><strong>No Tokenization / NFTs:</strong> Strictly prohibited from minting as NFTs, tokens, or derivative on-chain assets.</li>
        <li><strong>No Standalone Redistribution:</strong> Do not re-upload, mirror, or redistribute media files independently without explicit written permission from MSSC.</li>
      </ul>"""

    rights_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noai, noimageai">
  <title>Rights &amp; Usage — MSSC Holographic Exhibition</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main class="container">
    <header class="site-header">
      <h1>MSSC — Holographic Exhibition</h1>
      <nav class="site-nav">
        <a href="index.html">Exhibition</a>
        <a href="philosophy.html">Philosophy</a>
        <a href="ipfs.html">IPFS / CID</a>
        <a href="rights.html" class="active">Rights &amp; Usage</a>
      </nav>
    </header>

    <article class="work-detail">
      <header class="work-header">
        <div class="work-id">Archival Protocol &middot; Legal &amp; Ethical Boundaries</div>
        <h1>Rights &amp; Usage</h1>
      </header>

      <section class="work-note">
{body_html}
      </section>
    </article>

    <footer class="site-footer">
      <p>Source document: <a href="RIGHTS_AND_USAGE.md">RIGHTS_AND_USAGE.md</a> &middot; <a href="https://substack.com/@holographicartcollection" target="_blank" rel="noopener noreferrer">substack.com/@holographicartcollection</a></p>
      <p>&copy; 2026 MSSC. All Rights Reserved. &middot; Fair, Curatorial &amp; Academic Access.</p>
    </footer>
  </main>
</body>
</html>
"""
    RIGHTS_HTML_FILE.write_text(rights_html, encoding="utf-8")


def build_cid_section(dir_cid: str, car_cid: str) -> str:
    esc_dir = html.escape(dir_cid)
    esc_car = html.escape(car_cid)

    if dir_cid and car_cid:
        return f"""
      <section class="work-ipfs">
        <h2>IPFS Fingerprints <a class="spec-link" href="../../ipfs.html">[How to Use CIDs ↗]</a></h2>
        <ul class="param-list ipfs-list">
          <li class="cid-row"><span class="param-label">Directory CID:</span> <code>{esc_dir}</code> <a href="https://ipfs.io/ipfs/{esc_dir}" target="_blank" rel="noopener noreferrer">[Verify ↗]</a></li>
          <li class="cid-row"><span class="param-label">Archive .car CID:</span> <code>{esc_car}</code> <a href="https://ipfs.io/ipfs/{esc_car}" target="_blank" rel="noopener noreferrer">[Retrieve ↗]</a></li>
        </ul>
      </section>"""
    elif dir_cid:
        return f"""
      <section class="work-ipfs">
        <h2>IPFS Fingerprint <a class="spec-link" href="../../ipfs.html">[How to Use CIDs ↗]</a></h2>
        <ul class="param-list ipfs-list">
          <li class="cid-row"><span class="param-label">Directory CID:</span> <code>{esc_dir}</code> <a href="https://ipfs.io/ipfs/{esc_dir}" target="_blank" rel="noopener noreferrer">[Verify ↗]</a></li>
        </ul>
      </section>"""
    else:
        return """
      <section class="work-ipfs">
        <h2>Archival Status <a class="spec-link" href="../../ipfs.html">[How to Use CIDs ↗]</a></h2>
        <ul class="param-list ipfs-list">
          <li><span class="param-label">State:</span> Archived in Git repository (IPFS fingerprints optional / pending).</li>
        </ul>
      </section>"""


def build_work_page(work_folder: Path) -> Optional[Dict[str, Any]]:
    yaml_files = sorted(work_folder.glob("metadata*.yaml"))
    if not yaml_files:
        return None

    meta = parse_simple_yaml(yaml_files[0].read_text(encoding="utf-8"))
    work_id = get_field(meta, "id", "work_id")
    if not work_id:
        work_id = work_folder.name.split("_")[0]

    if work_id in HIDDEN_WORKS:
        return None

    title = get_field(meta, "title") or work_folder.name
    date_str = get_field(meta, "date")
    local_time = get_field(meta, "local_time", "time")
    timezone = get_field(meta, "timezone")
    atmosphere = get_field(meta, "atmosphere")
    temp_c = get_field(meta, "ambient_temperature_celsius", "temperature_celsius")
    apparent_c = get_field(meta, "apparent_temperature_celsius")
    aqi = get_field(meta, "local_aqi", "air_quality_index_aqi")
    schumann = get_field(meta, "schumann_resonance_hz")
    category = get_field(meta, "category", "medium")
    dimensions = get_field(meta, "dimensions")
    doc_process = get_field(meta, "documentation_process")

    dir_cid = get_field(meta, "directory_cid")
    car_cid = get_field(meta, "archive_car_cid", "car_cid")

    readme_files = sorted(work_folder.glob("README*.md"))
    readme_path = readme_files[0] if readme_files else None
    excerpts = extract_excerpt(readme_path)
    if not excerpts:
        desc = get_field(meta, "archival_description")
        if desc:
            excerpts = [desc]

    media_file = find_media_file(work_folder)
    media_html = ""
    if media_file:
        fname = html.escape(media_file.name)
        ext = media_file.suffix.lower()
        if ext in AUDIO_EXTS:
            media_html = f"""
      <div class="media-stage">
        <audio controls preload="metadata" src="{fname}">
          Your browser does not support the audio element.
        </audio>
      </div>"""
        elif ext in IMAGE_EXTS:
            media_html = f"""
      <figure class="media-stage">
        <img src="{fname}" alt="{html.escape(title)}" loading="lazy">
      </figure>"""

    params: List[tuple] = []
    if date_str:
        dt_val = date_str
        if local_time:
            dt_val += f" · {local_time}"
        if timezone:
            dt_val += f" ({timezone})"
        params.append(("Timestamp", dt_val))
    if category:
        params.append(("Medium", category))
    if dimensions:
        params.append(("Dimensions", dimensions))
    if atmosphere:
        params.append(("Atmosphere", atmosphere))
    if temp_c:
        t_val = f"{temp_c}°C"
        if apparent_c:
            t_val += f" (Feels like {apparent_c}°C)"
        params.append(("Temperature", t_val))
    if aqi:
        params.append(("Local AQI", aqi))
    if schumann:
        params.append(("Schumann Resonance", f"{schumann} Hz"))
    if doc_process:
        params.append(("Process", doc_process))

    param_rows = "\n".join(
        f'        <li><span class="param-label">{html.escape(k)}:</span> {html.escape(v)}</li>'
        for k, v in params
    )

    ipfs_section = build_cid_section(dir_cid, car_cid)
    excerpt_parts = []
    for p in excerpts:
        if p.startswith("### "):
            excerpt_parts.append(f"      <h3>{html.escape(p[4:].strip())}</h3>")
        else:
            excerpt_parts.append(f"      <p>{html.escape(p)}</p>")
    excerpt_html = "\n".join(excerpt_parts)

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noai, noimageai">
  <title>{html.escape(work_id)} — {html.escape(title)} | MSSC Holographic Exhibition</title>
  <link rel="stylesheet" href="../../style.css">
</head>
<body>
  <main class="container">
    <nav class="site-nav">
      <a href="../../index.html">Exhibition</a>
      <a href="../../philosophy.html">Philosophy</a>
      <a href="../../ipfs.html">IPFS / CID</a>
      <a href="../../rights.html">Rights &amp; Usage</a>
    </nav>

    <article class="work-detail">
      <header class="work-header">
        <div class="work-id">Holographic Life Anchor · {html.escape(work_id)}</div>
        <h1>{html.escape(title)}</h1>
      </header>
{media_html}

      <section class="work-params">
        <h2>Field &amp; Archival Parameters</h2>
        <ul class="param-list">
{param_rows}
        </ul>
      </section>

      <section class="work-note">
        <h2>Archival Note</h2>
{excerpt_html}
      </section>
{ipfs_section}
    </article>

    <footer class="site-footer">
      <p>&copy; 2026 MSSC. All Rights Reserved. &middot; <a href="https://substack.com/@holographicartcollection" target="_blank" rel="noopener noreferrer">Substack (@holographicartcollection)</a></p>
    </footer>
  </main>
</body>
</html>
"""
    out_file = work_folder / "index.html"
    out_file.write_text(page_html, encoding="utf-8")

    return {
        "id": work_id,
        "title": title,
        "date": date_str,
        "folder": work_folder.name,
    }


def build_index(works: List[Dict[str, Any]]) -> None:
    items_html = []
    for w in works:
        href = f"works/{html.escape(w['folder'])}/index.html"
        items_html.append(
            f'        <li class="work-entry"><a href="{href}"><span class="entry-id">{html.escape(w["id"])}</span><span class="entry-title">{html.escape(w["title"])}</span><span class="entry-date">{html.escape(w["date"])}</span></a></li>'
        )

    entries_block = "\n".join(items_html)

    index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noai, noimageai">
  <title>MSSC — Holographic Exhibition</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main class="container">
    <header class="site-header">
      <h1>MSSC — Holographic Exhibition</h1>
      <nav class="site-nav">
        <a href="index.html" class="active">Exhibition</a>
        <a href="philosophy.html">Philosophy</a>
        <a href="ipfs.html">IPFS / CID</a>
        <a href="rights.html">Rights &amp; Usage</a>
      </nav>
    </header>

    <section class="manifesto-banner">
      <p>Current texts, lossless audio, and high-resolution scans presented here are merely Transitional Capsules constrained by contemporary hardware. What is constructed here is a cross-temporal Holographic Life Art Archive—where every work stands as an independent Holographic Life Anchor—rather than flat digital art.</p>
    </section>

    <section class="exhibition-catalog">
      <h2>Catalog</h2>
      <ul class="work-list">{entries_block}</ul>
    </section>

    <footer class="site-footer">
      <p>Daily notes &amp; essays: <a href="https://substack.com/@holographicartcollection" target="_blank" rel="noopener noreferrer">substack.com/@holographicartcollection</a></p>
      <p>&copy; 2026 MSSC. All Rights Reserved. &middot; <a href="ipfs.html">IPFS &amp; Dual-CID Guide</a> &middot; Fair, Curatorial &amp; Academic Access.</p>
    </footer>
  </main>
</body>
</html>
"""
    INDEX_FILE.write_text(index_html, encoding="utf-8")


def main() -> None:
    if not WORKS_DIR.exists():
        print("works/ directory not found.")
        return

    works: List[Dict[str, Any]] = []
    for folder in sorted(WORKS_DIR.iterdir()):
        if folder.is_dir() and not folder.name.startswith("."):
            info = build_work_page(folder)
            if info:
                works.append(info)

    build_index(works)
    build_rights_page()
    sync_static_nav_links()
    print(f"Built exhibition with {len(works)} work(s), generated rights.html, and synced static nav links.")


if __name__ == "__main__":
    main()
