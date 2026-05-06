import argparse
from pathlib import Path

# Parse args and optionally reset the DB before importing translator.
# Importing translator starts a background thread that opens a DB connection,
# so the reset must happen first to avoid a concurrent CREATE TABLE conflict.
parser = argparse.ArgumentParser(description="Generate test translation data.")
parser.add_argument(
    "--reset",
    action="store_true",
    help="Truncate translation_usage before inserting (avoids duplicate rows on re-runs).",
)
args = parser.parse_args()

if args.reset:
    from db import get_connection, init_db
    conn = get_connection()
    init_db(conn)
    conn.execute("DELETE FROM translation_usage")
    conn.close()
    print("Database reset.\n")

import deepl
import translator
from translator import translate, translate_document, query_by_language_pair

# ── Ensure test_docs directories exist ────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent
DOCS_DIR = SCRIPT_DIR / "test_docs"
OUTPUT_DIR = DOCS_DIR / "output"
DOCS_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

demo_txt = DOCS_DIR / "demo.txt"
if not demo_txt.exists():
    demo_txt.write_text("This is a DeepL demo document.")

demo_html = DOCS_DIR / "demo.html"
if not demo_html.exists():
    demo_html.write_text(
        "<!DOCTYPE html><html><body><p>This is a DeepL demo document.</p></body></html>"
    )

demo_srt = DOCS_DIR / "demo.srt"
if not demo_srt.exists():
    demo_srt.write_text(
        "1\n00:00:01,000 --> 00:00:04,000\nThis is a DeepL demo document.\n"
    )

# Minimal SVG used to trigger the "unsupported document type" error case.
demo_svg = DOCS_DIR / "demo.svg"
if not demo_svg.exists():
    demo_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text y="20">DeepL</text></svg>')

# ── Text translation test cases ───────────────────────────────────────────────
test_cases = [
    # (texts, target_lang, reporting_tag)
    (["Guten Morgen!", "Wie geht es Ihnen?"], "EN-US", "team-alpha"),
    (["Bonjour tout le monde.", "Merci beaucoup."], "EN-US", "team-alpha"),
    (["Hello, how are you?", "Good morning!"], "DE", "team-beta"),
    (["The weather is nice today."], "FR", "team-beta"),
    (["Gracias por su ayuda."], "EN-US", "team-gamma"),
    (["Ich liebe Berlin.", "Das ist sehr gut."], "ES", "team-gamma"),
    (["今日はいい天気ですね。"], "EN-US", None),
    (["Please translate this document carefully."], "DE", "team-alpha"),
]

print("Sending text translations...\n")
for texts, target_lang, tag in test_cases:
    results = translate(texts, target_lang=target_lang, reporting_tag=tag)
    tag_label = tag or "(no tag)"
    for text, result in zip(texts, results):
        print(f"  [{tag_label}] {text!r} → {result.text!r}  ({result.billed_characters} chars, {result.detected_source_lang}→{target_lang})")

# ── Document translation test cases ───────────────────────────────────────────
doc_cases = [
    # (input_path, target_lang, reporting_tag)
    (demo_txt,  "DE",  "team-alpha"),
    (demo_txt,  "FR",  "team-beta"),
    (demo_txt,  "JA",  "team-alpha"),
    (demo_html, "DE",  "team-beta"),
    (demo_html, "FR",  "team-gamma"),
    (demo_html, "JA",  "team-gamma"),
    (demo_srt,  "DE",  "team-alpha"),
    (demo_srt,  "FR",  "team-beta"),
    (demo_srt,  "JA",  "team-gamma"),
]

print("\nSending document translations...\n")
for input_path, target_lang, tag in doc_cases:
    stem = input_path.stem
    ext = input_path.suffix
    output_path = OUTPUT_DIR / f"{stem}_{target_lang}{ext}"
    translate_document(
        str(input_path),
        str(output_path),
        target_lang=target_lang,
        reporting_tag=tag,
    )
    tag_label = tag or "(no tag)"
    print(f"  [{tag_label}] {input_path.name} → {output_path.name}  (target: {target_lang})")

# ── Real error cases ───────────────────────────────────────────────────────────
print("\nGenerating real errors...\n")

# 1. Bad API key → expect 403 AuthorizationException
real_client = translator._client
translator._client = deepl.DeepLClient("my-api-key")
try:
    translate(["Hello world"], target_lang="DE", reporting_tag="team-alpha")
except Exception as e:
    print(f"  [error 1 - bad key] {type(e).__name__} (HTTP {getattr(e, 'http_status_code', '?')}): {e}")
finally:
    translator._client = real_client

# 2. Unsupported target language (Klingon) → expect 400
try:
    translate(["Hello world"], target_lang="tlh", reporting_tag="team-beta")
except Exception as e:
    print(f"  [error 2 - klingon] {type(e).__name__} (HTTP {getattr(e, 'http_status_code', '?')}): {e}")

# 3. Document translation with same source and target language (EN → EN-US)
try:
    translate_document(
        str(demo_txt),
        str(OUTPUT_DIR / "error_same_lang.txt"),
        target_lang="EN-US",
        source_lang="EN",
        reporting_tag="team-gamma",
    )
except Exception as e:
    print(f"  [error 3 - same lang] {type(e).__name__} (HTTP {getattr(e, 'http_status_code', '?')}): {e}")

# 4. Unsupported document type (SVG)
try:
    translate_document(
        str(demo_svg),
        str(OUTPUT_DIR / "demo_DE.svg"),
        target_lang="DE",
        reporting_tag="team-alpha",
    )
except Exception as e:
    print(f"  [error 4 - svg] {type(e).__name__} (HTTP {getattr(e, 'http_status_code', '?')}): {e}")

# Wait for the log worker to flush all queued entries before exiting
translator._log_queue.join()

# ── Usage summary ─────────────────────────────────────────────────────────────
print("\n--- Usage by language pair ---\n")
df = query_by_language_pair()
print(df.to_string(index=False))
