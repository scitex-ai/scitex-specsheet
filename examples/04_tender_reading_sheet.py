"""Build an invented twelve-point reading sheet and its four-column proposal."""

import json
import subprocess
from pathlib import Path

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.columns import form_columns

from scitex_specsheet.pages import build

# Each entry supplies the original, the response and the recorded prototype output.
POINTS = (
    ("Queue number", "show the current queue number", "Ticket A012"),
    ("Next number", "advance the queue by one", "A012 -> A013"),
    ("Service desk", "show which desk is serving", "Desk 2"),
    ("Waiting count", "show how many people are waiting", "4 waiting"),
    ("Service pause", "show when service is paused", "Service paused"),
    ("Service resume", "show when service resumes", "Now serving A014"),
    ("Ticket time", "show the time a ticket was issued", "Issued at 10:08"),
    ("Ticket history", "show recently served tickets", "A011, A012, A013"),
    ("Large text", "offer a large-text display", "Ticket A015"),
    ("Connection state", "show when the connection is lost", "Offline"),
    ("Reconnection", "show when the connection recovers", "Online"),
    ("End of day", "show the number of tickets served today", "42 tickets served"),
)
SECONDS = 3


def make_sources(src, rows):
    pdf = load_pymupdf()
    for key, name in (("spec", "requirements.pdf"), ("proposal", "response.pdf")):
        with pdf.open() as document:
            for first in range(0, len(rows), 4):
                page = document.new_page()
                for offset, row in enumerate(rows[first : first + 4]):
                    page.insert_text((48, 75 + offset * 52), f"{row['ref']} {row[key]}")
            document.save(src / name)


def make_demo(src, frames):
    pdf = load_pymupdf()
    frames.mkdir()
    with pdf.open() as document:
        for index, (title, _, value) in enumerate(POINTS, 1):
            page = document.new_page(width=640, height=360)
            page.draw_rect(page.rect, fill=(0.06, 0.17, 0.24), color=None)
            page.insert_text(
                (46, 64),
                "QUEUE DISPLAY / SAMPLE DATA",
                fontsize=18,
                color=(0.7, 0.9, 0.9),
            )
            page.insert_text((46, 133), title, fontsize=32, color=(1, 1, 1))
            page.insert_text((46, 220), value, fontsize=38, color=(1, 0.88, 0.5))
            page.get_pixmap().save(frames / f"{index:02}.png")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-framerate",
            f"1/{SECONDS}",
            "-i",
            str(frames / "%02d.png"),
            "-r",
            "24",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            str(src / "queue-demo.mp4"),
        ],
        check=True,
        timeout=90,
    )


def write_example(folder):
    src = folder / "src"
    src.mkdir(parents=True)
    rows = []
    for index, (title, requirement, value) in enumerate(POINTS, 1):
        number = f"1.{index}"
        spec = f"The display shall {requirement}."
        response = f"The display will {requirement}."
        rows.append(
            {
                "group": "Queue display",
                "ref": number,
                "source": "requirements.pdf",
                "spec": spec,
                "proposal_source": "response.pdf",
                "proposal": response,
                "proof": {
                    "text": "The [display layout](https://www.w3.org/TR/SVG2/) uses an SVG panel."
                },
                "implementation": f"- [x] Displayed {value}.\n\n![Queue panel](src/queue-panel.svg)",
                "checks": [f"Saw {value}."],
                "status": "shown",
                "clips": [
                    {
                        "id": f"queue-{index}",
                        "start": (index - 1) * SECONDS,
                        "title": title,
                    }
                ],
                "excerpts": [
                    {
                        "column": "spec",
                        "document": "requirements.pdf",
                        "parts": [{"page": 1 + (index - 1) // 4, "quote": spec}],
                    }
                ],
            }
        )
    case = {
        "client": "Example Library",
        "vendor": "Example Workshop",
        "lang": "en",
        "project": "Queue display",
        "title": "Queue display reading sheet",
        "date": "2030-01-02",
        "version": "1.0",
        "video": "queue-demo.mp4",
        "spec_text": "requirements.pdf",
        "proposal_text": "response.pdf",
        "documents": {"requirements.pdf": {"share": True, "cutout": "mark"}},
        "columns": form_columns("en"),
        "rows": rows,
        "chapters": [
            {"title": title, "start": index * SECONDS}
            for index, (title, _, _) in enumerate(POINTS)
        ],
    }
    (src / "case.json").write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
    (src / "queue-panel.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 140">'
        '<rect width="320" height="140" rx="12" fill="#102c3d"/>'
        '<text x="24" y="43" fill="#bde9e9" font-size="16">QUEUE DISPLAY</text>'
        '<text x="24" y="102" fill="#ffe080" font-size="44">Ticket A012</text>'
        "</svg>\n",
        encoding="utf-8",
    )
    make_sources(src, rows)
    make_demo(src, folder / "frames")
    build.run(folder, build=True)
    build.lint(folder)
    build.export(folder, folder / "proposal.zip", form="technical-proposal")


if __name__ == "__main__":
    import scitex as stx

    @stx.session
    def main(folder: str):
        """Create the invented reading sheet and proposal in a new folder."""
        output = Path(folder).resolve()
        write_example(output)
        print(output / "index.html")
        print(output / "proposal.zip")
        return 0

    main()
