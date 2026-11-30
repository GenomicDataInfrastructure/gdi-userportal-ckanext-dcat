"""
A value that is not an integer where the schema wants one is kept as it is, so that the schema rejects it
and the harvester can report it, instead of being dropped without a trace. Without a CKAN database.
"""
import os
from unittest import mock

import pytest
import yaml
from rdflib import Graph, URIRef

import ckanext.dcat
from ckanext.dcat.profiles import EuropeanHealthDCATAPProfile, base

SCHEMA_PATH = os.path.join(os.path.dirname(ckanext.dcat.__file__), "schemas", "health_dcat_ap.yaml")
DATASET = URIRef("http://example.org/dataset")

PREFIXES = """
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix healthdcatap: <http://healthdataportal.eu/ns/health#> .
"""


def _parse(body, keep_invalid_values=True):
    turtle = f"""{PREFIXES}
<http://example.org/dataset> a dcat:Dataset ;
    dct:title "Test dataset" ;
    {body} .
"""
    with open(SCHEMA_PATH) as f:
        schema = yaml.safe_load(f)

    graph = Graph()
    graph.parse(data=turtle, format="turtle")

    with mock.patch.object(base, "get_action", lambda name: lambda ctx, data: schema):
        profile = EuropeanHealthDCATAPProfile(graph)
        profile.keep_invalid_values = keep_invalid_values
        return profile.parse_dataset({"extras": []}, DATASET)


@pytest.mark.parametrize("key, predicate", [
    ("number_of_records", "numberOfRecords"),
    ("number_of_unique_individuals", "numberOfUniqueIndividuals"),
    ("min_typical_age", "minTypicalAge"),
    ("max_typical_age", "maxTypicalAge"),
])
class TestHealthIntegers:
    def test_a_number_is_read_as_an_integer(self, key, predicate):
        assert _parse(f'healthdcatap:{predicate} "1000"')[key] == 1000

    def test_a_value_that_is_not_a_number_is_kept_as_it_is(self, key, predicate):
        assert _parse(f'healthdcatap:{predicate} "about 1000"')[key] == "about 1000"

    def test_no_value_leaves_the_key_out(self, key, predicate):
        assert key not in _parse('dct:description "x"')


def test_zero_is_a_value():
    assert _parse('healthdcatap:numberOfRecords "0"')["number_of_records"] == 0


def test_a_byte_size_that_is_not_a_number_is_kept_as_it_is():
    turtle = 'dcat:distribution [ a dcat:Distribution ; dcat:byteSize "large" ]'

    assert _parse(turtle)["resources"][0]["size"] == "large"


def test_a_byte_size_that_is_a_number_is_an_integer():
    turtle = 'dcat:distribution [ a dcat:Distribution ; dcat:byteSize "2048" ]'

    assert _parse(turtle)["resources"][0]["size"] == 2048


class TestOffByDefault:
    """A parser that is not asked to keep invalid values leaves them out, as before."""

    def test_a_value_that_is_not_a_number_is_left_out(self):
        assert "number_of_records" not in _parse('healthdcatap:numberOfRecords "about 1000"', keep_invalid_values=False)

    def test_a_byte_size_that_is_not_a_number_is_left_out(self):
        turtle = 'dcat:distribution [ a dcat:Distribution ; dcat:byteSize "large" ]'

        assert "size" not in _parse(turtle, keep_invalid_values=False)["resources"][0]

    def test_a_number_is_still_an_integer(self):
        assert _parse('healthdcatap:numberOfRecords "1000"', keep_invalid_values=False)["number_of_records"] == 1000

    def test_the_profile_default_is_off(self):
        assert EuropeanHealthDCATAPProfile.keep_invalid_values is False


class TestTheParserHandsTheFlagToItsProfiles:
    class Recorder:
        flags = []

        def __init__(self, graph, dataset_type="dataset", compatibility_mode=False):
            pass

        def parse_dataset(self, dataset_dict, dataset_ref):
            self.flags.append(self.keep_invalid_values)
            return dataset_dict

    @pytest.mark.parametrize("flag", [True, False])
    def test_datasets_and_series(self, flag):
        from ckanext.dcat.processors import RDFParser

        parser = RDFParser(profiles=["euro_dcat_ap_3"], keep_invalid_values=flag)
        parser._profiles = [self.Recorder]
        parser.parse(
            "@prefix dcat: <http://www.w3.org/ns/dcat#> . <http://e/d> a dcat:Dataset . <http://e/s> a dcat:DatasetSeries .",
            _format="turtle",
        )
        self.Recorder.flags = []

        list(parser.datasets())
        list(parser.dataset_series())

        assert self.Recorder.flags == [flag, flag]

    def test_the_parser_default_is_off(self):
        from ckanext.dcat.processors import RDFParser

        assert RDFParser(profiles=["euro_dcat_ap_3"]).keep_invalid_values is False
