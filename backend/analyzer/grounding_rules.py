"""Fact-grounding rules that the code puts in the system prompt of every cover-letter and
tailor call. The editable templates are per-account settings and seed_settings never
rewrites a stored one, so a rule that lives only in a template never reaches an existing
install."""

COVER_LETTER_GROUNDING = (
    "Grounding rules (they override any other instruction):\n"
    "- Claim no tenure, years of experience or career span beyond what the resume dates "
    "show (no 'for the past decade', no 'my whole career').\n"
    "- Claim no scope the resume does not state: team size, scale, ownership, domains or "
    "systems (no 'serving infrastructure' unless the resume says serving).\n"
    "- Name only tools and systems the resume names, in the use the resume gives them "
    "(a tool the resume lists for training stays training).\n"
    "- If the job asks for something the resume lacks, leave it out. Do not imply it."
)

TAILOR_GROUNDING = (
    "Grounding rules for the summary and the main bullets (they override any other "
    "instruction):\n"
    "- Claim no tenure, years of experience or scope beyond the dates and facts of the "
    "source resume.\n"
    "- Keep the facts of each bullet: its action, object, numbers and outcome. Change the "
    "wording, not the meaning ('post-mortem action items' must not become "
    "'failure-mode findings'). Naming the same work with the job's own term is wording "
    "('identity checks' may become 'ID&V' when the job says ID&V).\n"
    "- Add no tools, systems or domains that the source resume does not name.\n"
    "- If the job asks for something the resume lacks, leave it out."
)


# An Application goes to an employer, so it permits no new bullet and no new fact (AC-02).
APPLICATION_GROUNDING = (
    "Grounding rules for an application (they override any other instruction):\n"
    "- The Master CV and the confirmed facts are the only sources about the candidate.\n"
    "- For each fact, copy one full sentence of a source. Do not join sentences or add a part. "
    "A translation into the language of the vacancy is the only permitted change.\n"
    "- Keep each bullet in the experience entry that has it in the Master CV.\n"
    "- Add no new bullet, skill, number, tool or claim. Do not write suggested_bullets.\n"
    "- Write only sentences with facts. Do not repeat the header lines of the CV.\n"
    "- If the job asks for something that the sources do not show, leave it out."
)


def tailor_grounding(notes: bool) -> str:
    """TAILOR_GROUNDING for one run. With tailor notes (routes_resumes._with_notes), a fact the
    candidate wrote in them counts as much as one the resume states."""
    if not notes:
        return TAILOR_GROUNDING
    return (TAILOR_GROUNDING.replace("the source resume", "the source resume or the candidate's notes")
            .replace("the resume lacks", "neither the resume nor the notes show"))
