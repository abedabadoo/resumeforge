"""Small offline document check for native release packages."""

from pathlib import Path


def check_quick_documents(directory: Path):
    from .cover_letter import export_pdf, quick_draft_text
    from .engine import run
    from .models import Bullet, ModelSettings, Profile, Role, RunRequest

    profile = Profile(
        name="Taylor Sample",
        contact="taylor@example.test",
        interests="Sewing, hiking",
        skills=["Customer service"],
        roles=[
            Role(
                id="shop",
                company="Sample Shop",
                title="Assistant",
                dates="2024 - Present",
                bullets=[
                    Bullet(
                        id="service",
                        text="Answered customer questions and scheduled appointments.",
                    )
                ],
            )
        ],
    )
    settings = ModelSettings(
        provider="none",
        workflow_mode="quick-part-time",
        draft_mode="grounded",
        wording_policy="verified",
    )
    posting = "Studio Associate at Sample Studio\nWelcome guests and answer customer questions. Manage appointment bookings."
    result = run(
        RunRequest(profile=profile, settings=settings, job_description=posting),
        directory,
    )
    assert result["status"] == "ready", result["status"]
    assert result["report"]["geometry_passed"]
    from pypdf import PdfReader

    text = PdfReader(directory / "resume.pdf").pages[0].extract_text()
    assert "Interests:" in text and "Sewing, hiking" in text
    letter = quick_draft_text(profile, "Sample Studio", "Studio Associate", posting)
    export_pdf(letter, profile, directory / "cover.pdf")
    assert (directory / "cover.pdf").stat().st_size > 1000
    print(
        "Packaged Quick resume and explicit cover-letter PDF checks passed", flush=True
    )
