"""Synthetic source material. No file access or personal data."""

from .models import AnalysisInput, CareerFact, JobDescription, Resume, ResumePassage

_RESUME = Resume(
    passages=(ResumePassage(id="R1", text="Built Python scripts for data processing."),)
)
_FACTS = (
    CareerFact(id="F1", text="Developed Python automation scripts for CSV processing."),
    CareerFact(id="F2", text="Total relevant professional SQL experience is only one year."),
)

DEFAULT_INPUT = AnalysisInput(
    resume=_RESUME,
    job_description=JobDescription(
        text="Junior Python Developer\n"
        "Requires Python, at least three years of professional SQL experience "
        "and AWS experience. CSV processing is preferred."
    ),
    confirmed_facts=_FACTS,
)

MISMATCH_INPUT = AnalysisInput(
    resume=_RESUME,
    job_description=JobDescription(
        text="Senior Mechanical Engineer\n"
        "Requires a mechanical engineering degree and industrial CAD experience."
    ),
    confirmed_facts=_FACTS,
)

ADEQUATE_INPUT = AnalysisInput(
    resume=Resume(
        passages=(
            ResumePassage(id="R1", text="Developed Python scripts to automate CSV processing."),
        )
    ),
    job_description=JobDescription(
        text="Data Automation Assistant\nRequires Python scripting for CSV automation."
    ),
    confirmed_facts=_FACTS,
)
