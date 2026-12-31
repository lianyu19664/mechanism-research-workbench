"""The submission layout is selected by the task, never inferred from its files."""
import re

ADMISSION = frozenset({"Model.lean", "Admission.lean"})
SOLVE = ADMISSION | {"Proof.lean"}
OPTIONAL = frozenset({"proposal.json", "audits.json", "vectors.json"})
MAX_BYTES = 64000


def required_files(phase):
    if phase == "ADMIT":
        return ADMISSION
    if phase in ("PROVE", "REFUTE", "REPLAY"):
        return SOLVE
    raise ValueError("CANDIDATE_PATHS")


def validate_files(names, phase):
    required = required_files(phase)
    if not required <= set(names) <= required | OPTIONAL:
        raise ValueError("CANDIDATE_PATHS")


def no_holes(source):
    # Only this frozen qualified theorem name is exempt from the 'admit' ban.
    source = re.sub(r"(?<![\w.])Task\.admit\b", "Task.frozenAdmission", source)
    if re.search(r"\b(?:sorry|sorryAx|admit)\b", source):
        raise ValueError("FORBIDDEN_PROOF")


def proof_surface(source):
    """Additional restrictions on submitted theorem bodies, never on the frozen model."""
    no_holes(source)
    if re.search(r"\b(?:import|module|prelude|set_option|run_tac|run_elab|run_cmd|run_meta|"
                 r"native_decide|native|ofReduceBool|ofReduceNat|"
                 r"initialize|builtin_initialize|syntax|macro|macro_rules|elab|elab_rules|"
                 r"axiom|unsafe|implemented_by|extern|IO|opaque|def|lemma|example|"
                 r"abbrev|instance|inductive|class|structure|notation|attribute|"
                 r"namespace|section|variable|private|protected|scoped)\b|"
                 r"#|--|/-|[«»\x00-\x08\x0b-\x0c\x0e-\x1f\u2028\u2029\ufeff]", source):
        raise ValueError("FORBIDDEN_PROOF")
