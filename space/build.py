"""Assemble the Hugging Face Space: the panel files plus the published results.

The Space is static: index.html loads stlite, which runs app.py with Streamlit inside the
visitor's browser (Pyodide), so it needs no server.

Usage (from the repository root, after `gtc-iq measure`, `qc` and `report`):
    uv run python space/build.py --out /tmp/space

Only measured tables and report figures are copied; the FITS files are never included.
"""

import argparse
import csv
import gzip
import io
import json
import shutil
from pathlib import Path

SPACE_FILES = ["app.py", "README.md"]
STLITE = "https://cdn.jsdelivr.net/npm/@stlite/browser@1.12.2/build"
REQUIREMENTS = ["pandas", "altair"]

INDEX = """<!doctype html>
<html lang="es">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Calidad de imagen de OSIRIS+ (GTC)</title>
    <link rel="stylesheet" href="{stlite}/stlite.css" />
  </head>
  <body>
    <div id="root"></div>
    <script type="module">
      import {{ mount }} from "{stlite}/stlite.js";
      mount(
        {{
          requirements: {requirements},
          entrypoint: "app.py",
          files: {files},
          streamlitConfig: {{ "client.toolbarMode": "viewer" }},
        }},
        document.getElementById("root"),
      );
    </script>
  </body>
</html>
"""
STAR_COLUMNS = ["product_id", "x", "y", "fwhm_px", "ellipticity_fit", "theta_rad"]
ROOT = Path(__file__).resolve().parents[1]


def write_stars(source: Path, target: Path) -> int:
    """Keep the columns the panel uses, rounded, gzipped with a fixed mtime (same bytes)."""
    rows = 0
    with (
        source.open(encoding="utf-8") as handle,
        gzip.GzipFile(target, "wb", mtime=0) as raw,
        io.TextIOWrapper(raw, encoding="utf-8", newline="") as text,
    ):
        writer = csv.writer(text)
        writer.writerow(STAR_COLUMNS)
        for row in csv.DictReader(handle):
            values = [row["product_id"]]
            values += [f"{float(row[c]):.4f}" if row[c] else "" for c in STAR_COLUMNS[1:]]
            writer.writerow(values)
            rows += 1
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    args = parser.parse_args()

    out: Path = args.out
    data = out / "data"
    data.mkdir(parents=True, exist_ok=True)
    for name in SPACE_FILES:
        shutil.copy2(Path(__file__).parent / name, out / name)
    for name in ("frames.csv", "qc.csv", "field.csv"):
        if (args.results / name).exists():
            shutil.copy2(args.results / name, data / name)
    stars = write_stars(args.results / "stars.csv", data / "stars.csv.gz")
    for png in sorted(args.reports.glob("*.png")):
        shutil.copy2(png, data / png.name)
    mounted = ["app.py", *(f"data/{p.name}" for p in sorted(data.iterdir()))]
    files = json.dumps({name: {"url": f"./{name}"} for name in mounted}, indent=2)
    index = INDEX.format(stlite=STLITE, requirements=json.dumps(REQUIREMENTS), files=files)
    (out / "index.html").write_text(index, encoding="utf-8")
    print(f"Space written to {out}: {stars} stars, {len(list(data.iterdir()))} data files")


if __name__ == "__main__":
    main()
