from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, render_template_string, request, send_file

from downloader import (
    ContentTypeValidationError,
    DouyinAPIError,
    DouyinDownloader,
    DownloadFailedError,
)
from utils import (
    InvalidDouyinURLError,
    LinkResolutionError,
    VideoIdExtractionError,
    setup_logging,
)


BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
DOWNLOAD_DIR = BASE_DIR / "downloads"
LOGGER = setup_logging(LOGS_DIR)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 5

PAGE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Douyin Downloader</title>
  <style>
    body { font-family: Segoe UI, sans-serif; max-width: 720px; margin: 3rem auto; padding: 0 1rem; }
    form { display: grid; gap: 0.75rem; }
    input, select, button { font-size: 1rem; padding: 0.6rem; }
    .error { color: #b30000; margin-bottom: 1rem; }
    .hint { color: #555; font-size: 0.9rem; }
  </style>
</head>
<body>
  <h1>Douyin Downloader</h1>
  <p class="hint">Paste a Douyin share link and download video/audio/cover.</p>
  {% if error %}
    <p class="error">{{ error }}</p>
  {% endif %}
  <form method="post">
    <input type="text" name="url" placeholder="https://v.douyin.com/xxxxx/" required>
    <select name="mode">
      <option value="video">Video (no watermark)</option>
      <option value="audio">Audio only</option>
      <option value="cover">Cover image</option>
    </select>
    <button type="submit">Download</button>
  </form>
</body>
</html>
"""


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok"}, 200


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template_string(PAGE_TEMPLATE)

    share_input = (request.form.get("url") or "").strip()
    mode = (request.form.get("mode") or "video").strip().lower()
    if mode not in {"video", "audio", "cover"}:
        mode = "video"

    if not share_input:
        return render_template_string(PAGE_TEMPLATE, error="Please provide a valid Douyin link.")

    with DouyinDownloader(
        output_dir=DOWNLOAD_DIR,
        timeout=(10, 30),
        max_retries=3,
        backoff_factor=1.0,
        logger=LOGGER,
    ) as downloader:
        try:
            result = downloader.download_from_share_url(
                share_input=share_input,
                mode=mode,
                show_progress=False,
            )
            return send_file(
                result.file_path,
                as_attachment=True,
                download_name=result.file_path.name,
            )
        except (
            InvalidDouyinURLError,
            LinkResolutionError,
            VideoIdExtractionError,
            DouyinAPIError,
            DownloadFailedError,
            ContentTypeValidationError,
        ) as exc:
            LOGGER.error("Web download failed: %s", exc)
            return render_template_string(PAGE_TEMPLATE, error=str(exc))
        except Exception as exc:  # pragma: no cover
            LOGGER.exception("Unexpected web error: %s", exc)
            return render_template_string(
                PAGE_TEMPLATE,
                error="Unexpected error occurred. Check logs/app.log for details.",
            )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
