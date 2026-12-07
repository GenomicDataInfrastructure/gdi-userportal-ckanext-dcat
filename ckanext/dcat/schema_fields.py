"""
What a scheming field says about itself, read the same way everywhere in the RDF profiles.

The profiles know the RDF side of a property (its predicate, its class, its vocabulary). Whether the CKAN
field holds a list of texts is the schema's to say: a profile asks here instead of repeating a check on the
validators.

Standard library only; the function takes a field of the loaded schema as a mapping.
"""
from typing import Mapping, Optional

# The scheming presets and validators that make a field a list of texts. A multi-select field (a vocabulary with
# choices) is a list of texts for a profile just as a free-text list is, and the dataset series presets store a
# list of series identifiers. gdi-userportal keeps the same set in its own schema_fields (it must run from start
# scripts, so it cannot import this module); a test in each repository pins it.
MULTIPLE_TEXT_PRESETS = frozenset(
    ("multiple_text", "multiple_select", "multiple_checkbox", "dataset_series_in_series")
)
MULTIPLE_TEXT_VALIDATORS = frozenset(("scheming_multiple_text", "scheming_multiple_choice", "series_validator"))


def _validator_names(validators) -> set:
    """The names in the ``validators`` of a field: a string (``a b`` or ``a, b``) or a list of names."""
    if isinstance(validators, str):
        validators = validators.replace(",", " ").split()
    return {str(name).split("(")[0].strip() for name in validators or ()}


def is_multiple_text(field: Optional[Mapping]) -> bool:
    """Whether a field holds a list of texts: one of the list presets or validators above.

    A field that is not in the schema holds one value, so None gives False.
    """
    if not field:
        return False
    return field.get("preset") in MULTIPLE_TEXT_PRESETS or bool(
        _validator_names(field.get("validators")) & MULTIPLE_TEXT_VALIDATORS
    )


def subfield(field: Optional[Mapping], name: str) -> Optional[Mapping]:
    """The repeating subfield of a field by name, or None when the field or the subfield is not in the schema."""
    return next((f for f in (field or {}).get("repeating_subfields", []) if f.get("field_name") == name), None)


def subfield_is_multiple_text(field: Optional[Mapping], name: str, default: bool) -> bool:
    """Whether a subfield holds a list of texts. ``default`` is the answer when the schema does not define it.

    The default is not one rule: a profile whose property is 0..n by the specification (an agent's telephone, a
    relationship) passes True, so that a schema without the subfield still gets a list; where the specification
    allows one value it passes False. Every call site states its choice.
    """
    sub = subfield(field, name)
    return default if sub is None else is_multiple_text(sub)
