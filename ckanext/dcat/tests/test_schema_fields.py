import pytest

from ckanext.dcat.schema_fields import (
    MULTIPLE_TEXT_PRESETS,
    MULTIPLE_TEXT_VALIDATORS,
    is_multiple_text,
    subfield,
    subfield_is_multiple_text,
)


@pytest.mark.parametrize(
    "field, expected",
    [
        (None, False),
        ({}, False),
        ({"field_name": "title"}, False),
        ({"field_name": "x", "validators": "ignore_missing unicode_safe"}, False),
        ({"field_name": "x", "preset": "multiple_text"}, True),
        ({"field_name": "x", "validators": "ignore_missing scheming_multiple_text"}, True),
        ({"field_name": "x", "validators": ["ignore_missing", "scheming_multiple_text"]}, True),
        ({"field_name": "x", "preset": "select"}, False),
        ({"field_name": "x", "preset": "multiple_select"}, True),
        ({"field_name": "x", "preset": "multiple_checkbox"}, True),
        ({"field_name": "x", "preset": "dataset_series_in_series"}, True),
        ({"field_name": "x", "validators": "scheming_required scheming_multiple_choice(x)"}, True),
        ({"field_name": "x", "validators": "ignore_missing series_validator"}, True),
        ({"field_name": "x", "validators": "scheming_multiple_text, ignore_missing"}, True),
        ({"field_name": "x", "validators": "not_a_series_validator"}, False),
    ],
)
def test_a_field_holds_a_list_of_texts_when_the_schema_says_so(field, expected):
    assert is_multiple_text(field) is expected


def test_the_set_of_list_presets_and_validators_is_the_one_gdi_userportal_keeps():
    # gdi-userportal has its own copy (it runs from start scripts and imports nothing); keep the two in step
    assert MULTIPLE_TEXT_PRESETS == {"multiple_text", "multiple_select", "multiple_checkbox", "dataset_series_in_series"}
    assert MULTIPLE_TEXT_VALIDATORS == {"scheming_multiple_text", "scheming_multiple_choice", "series_validator"}


FIELD = {
    "field_name": "publisher",
    "repeating_subfields": [
        {"field_name": "name"},
        {"field_name": "telephone", "preset": "multiple_text"},
    ],
}


def test_a_subfield_is_found_by_name():
    assert subfield(FIELD, "telephone") is FIELD["repeating_subfields"][1]


@pytest.mark.parametrize("field, name", [(None, "name"), ({}, "name"), (FIELD, "email")])
def test_a_subfield_that_the_schema_lacks_is_none(field, name):
    assert subfield(field, name) is None


@pytest.mark.parametrize("default", [True, False])
def test_a_subfield_that_the_schema_lacks_gets_the_default_of_the_caller(default):
    assert subfield_is_multiple_text(FIELD, "email", default=default) is default
    assert subfield_is_multiple_text(None, "email", default=default) is default


def test_a_subfield_that_the_schema_defines_ignores_the_default():
    assert subfield_is_multiple_text(FIELD, "telephone", default=False) is True
    assert subfield_is_multiple_text(FIELD, "name", default=True) is False
