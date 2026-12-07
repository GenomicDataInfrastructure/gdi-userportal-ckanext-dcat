"""
A value that a profile reads as a list is stored as a list when the schema field is a list of texts, whichever
list preset or validator declares it, and as a JSON string otherwise (the field has no way to hold a list).
"""
import json

import pytest
from rdflib import Graph

from ckanext.dcat.profiles import RDFProfile

VALUES = ["a", "b"]


def _profile(field):
    profile = RDFProfile(Graph())
    profile._schema_field = lambda key: field
    profile._schema_resource_field = lambda key: field
    return profile


LIST_FIELDS = [
    {"field_name": "x", "preset": "multiple_text"},
    {"field_name": "x", "preset": "multiple_select", "choices": []},
    {"field_name": "x", "preset": "multiple_checkbox", "choices": []},
    {"field_name": "x", "validators": "scheming_required scheming_multiple_choice"},
]


@pytest.mark.parametrize("field", LIST_FIELDS)
def test_a_list_field_keeps_the_list(field):
    assert _profile(field)._set_list_dataset_value({}, "x", VALUES) == {"x": VALUES}
    assert _profile(field)._set_list_resource_value({}, "x", VALUES) == {"x": VALUES}


@pytest.mark.parametrize("field", [{"field_name": "x"}, {"field_name": "x", "preset": "select"}])
def test_a_field_that_is_not_a_list_gets_a_json_string(field):
    assert _profile(field)._set_list_dataset_value({}, "x", VALUES) == {"x": json.dumps(VALUES)}
    assert _profile(field)._set_list_resource_value({}, "x", VALUES) == {"x": json.dumps(VALUES)}


def test_a_value_without_a_schema_field_is_kept_as_a_json_string_extra():
    assert _profile(None)._set_list_dataset_value({}, "x", VALUES) == {
        "extras": [{"key": "x", "value": json.dumps(VALUES)}]
    }
