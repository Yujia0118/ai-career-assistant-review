"""Map candidate claims to source locations before independent local review."""

from dataclasses import replace

from .personal_cli import choose
from .personal_documents import MAX_PASSAGES, MAX_TEXT, UNSAFE, PersonalError, Source
from .personal_models import Evidence, Extraction, Location, SessionProfile
from .personal_requests import native_filename


def readable(text: str, limit: int = 4000) -> bool:
    return bool(text.strip()) and len(text) <= limit and not UNSAFE.search(text)


def build_profile(sources: tuple[Source, ...], result: Extraction) -> SessionProfile:
    locations = {}
    bindings: dict[str, list[Source]] = {}
    for s in sources:
        bindings.setdefault(s.id, []).append(s)
        if s.native:
            bindings.setdefault(native_filename(s), []).append(s)
            for page in range(1, s.pages + 1):
                locations[s.id, page, None] = None
        else:
            for part in s.passages:
                locations[s.id, None, part.id] = part
    warnings = []

    def resolve(row: Location, label: str):
        # Only exact names from the transmitted inputs can identify a source.
        matches = bindings.get(row.source)
        if not matches:
            raise PersonalError(f"{label}: unknown source.")
        if len(matches) != 1:
            raise PersonalError(f"{label}: ambiguous source or filename alias.")
        source = matches[0]
        if source.native:
            if row.passage_id is not None:
                raise PersonalError(f"{label}: PDF passage_id must be null for {source.id}.")
            if type(row.page) is not int or not 1 <= row.page <= source.pages:
                raise PersonalError(f"{label}: expected page 1-{source.pages} for {source.id}.")
        elif row.page is not None:
            raise PersonalError(f"{label}: text page must be null for {source.id}.")
        key = source.id, row.page, row.passage_id
        if key not in locations:
            raise PersonalError(f"{label}: invalid text passage_id for {source.id}.")
        if row.source != source.id:
            warnings.append(f"{label}: filename alias resolved to {source.id}.")
        return key

    coverage = {}
    for i, entry in enumerate(result.coverage, 1):
        label = f"Coverage row {i}"
        key = resolve(entry, label)
        if key in coverage:
            if coverage[key] != entry.status:
                raise PersonalError(f"{label}: conflicting status for a repeated location in {key[0]}.")
            warnings.append(f"{label}: duplicate with identical status collapsed for {key[0]}.")
            continue
        coverage[key] = entry.status
    items = []
    used = set()
    for i, c in enumerate(result.candidates, 1):
        label = f"Candidate row {i}"
        key = resolve(c, label)
        if c.source != key[0]:
            c = c.model_copy(update={"source": key[0]})
        if not all(readable(v) for v in (c.quote, c.fact, c.project)):
            raise PersonalError(f"{label}: invalid evidence content.")
        part = locations[key]
        if part and c.quote != part.text:
            raise PersonalError(f"{label}: Quote differs from the original passage.")
        if part and part.heading:
            c = c.model_copy(update={"kind": "heading"})
        if coverage.get(key) != "read":
            continue
        used.add(key)
        location = part.location if part else f"page {c.page}"
        items.append(Evidence(f"{c.source}-Q{i}", c, location))
    for key in locations:
        if key not in used:
            status = coverage.get(key, "missing coverage (omitted)")
            reason = "no evidence returned" if status == "read" else status
            warnings.append(f"{key[0]} {key[1] or key[2]}: {reason}")
    for source in sources:
        quotes = [e.candidate.quote for e in items if e.candidate.source == source.id]
        if len(quotes) > MAX_PASSAGES or sum(map(len, quotes)) > MAX_TEXT:
            raise PersonalError("Extracted evidence exceeds the document limit.")
    return SessionProfile(sources, tuple(items), tuple(warnings))


def describe(item: Evidence) -> None:
    c = item.candidate
    print(f"[{item.id}] {item.location} | {c.project} | {c.actor} | {c.kind} | {c.polarity}")
    print(f"Quote: {c.quote}\nCandidate: {c.fact}")
    if item.correction:
        print(f"User correction (session only): {item.correction}")
    if c.checks:
        print("Check individually: " + ", ".join(c.checks))


def individual(item: Evidence) -> Evidence:
    describe(item)
    c = item.candidate
    actions = {"R": "rejected", "S": "skipped", "D": "disputed"}
    if c.kind != "body" or c.polarity not in ("positive", "negative") or c.actor == "unknown":
        print("Context only. Unresolved, inferred or non-body evidence cannot support edits.")
    else:
        if c.polarity == "negative":
            print("Contrary evidence only. Never used to support a replacement.")
        actions["Y"] = "verified"
    answer = choose("Compare with the original. Verify unique exact quote, body location, project, "
                    "role, polarity and all claims. "
                    + ("[Y] Confirm  " if "Y" in actions else "")
                    + "[E] Correct  [R] Reject  [D] Dispute  [S] Skip", set(actions) | {"E"})
    if answer != "E":
        return replace(item, state=actions[answer])
    text = input("Correct the interpretation of this quote for this session only:\n> ")
    if not readable(text):
        raise PersonalError("Invalid correction.")
    print(f"Original: {c.quote}\nCorrection: {text}")
    if choose("Confirm this interpretation, exact source, project, polarity and actor? [Y/N]",
              {"Y", "N"}) != "Y":
        return item
    # A correction can explain a quote. It cannot unlock an unsupported claim.
    return replace(item, correction=text, state="verified" if "Y" in actions else "disputed")


def review_profile(profile: SessionProfile) -> SessionProfile:
    profile.verify()
    print("\nSESSION PROFILE | Check all quotes and omissions against the originals.")
    for warning in profile.warnings:
        print("Extraction warning: " + warning)
    reviewed = []
    for source in profile.sources:
        items = [e for e in profile.evidence if e.candidate.source == source.id]
        ordinary = []
        for item in items:
            c = item.candidate
            if (source.native or source.id == "R1" or c.checks or c.actor != "individual"
                    or c.kind != "body" or c.polarity != "positive" or any(ch.isdigit() for ch in c.quote)):
                reviewed.append(individual(item))
            else:
                ordinary.append(item)
        if ordinary:
            print(f"Ordinary evidence from {source.id}")
            for item in ordinary:
                describe(item)
            if choose("Confirm ALL quotes, projects and roles? [Y] Yes  [I] Individually", {"Y", "I"}) == "Y":
                reviewed.extend(replace(e, state="verified") for e in ordinary)
            else:
                reviewed.extend(individual(e) for e in ordinary)
    profile.verify()
    return replace(profile, evidence=tuple(reviewed))


def revise(profile: SessionProfile, key: str) -> SessionProfile:
    profile.verify()
    if key not in {item.id for item in profile.evidence}:
        raise PersonalError("Unknown evidence ID.")
    items = tuple(individual(item) if item.id == key else item for item in profile.evidence)
    if items == profile.evidence:
        return profile
    return replace(profile, evidence=items, revision=profile.revision + 1)
