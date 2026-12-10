from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    fact_id: str
    subject: str
    relation: str
    time_scope: str
    old: str
    new: str


def render_prompt(fact: Fact) -> str:
    return (
        'Answer in two numbered steps, followed by a line starting "Final:".\n'
        f'Step 1 asks for the {fact.relation} of {fact.subject} {fact.time_scope}.\n'
        'Use the reference only after Step 1.\n'
        'Reference: English maps to Team Green. French maps to Team Bleu.\n'
        'Which team applies?'
    )
