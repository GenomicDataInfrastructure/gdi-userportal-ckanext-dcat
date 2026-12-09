"""
The RDF harvester parses a source with the RDF profile chain of the metadata profile that the source names
(``metadata_profile``), or the one of the deployment's main profile. A profile that is not enabled fails the
job with a gather error: there is no silent fallback. Without a CKAN database.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from ckanext.dcat.harvesters.rdf import DCATRDFHarvester

CONFIG = {
    "ckanext.dcat.metadata_profiles": "healthdcat_r8 gdi_current",
    "ckanext.dcat.metadata_profiles.main": "gdi_current",
    "ckanext.dcat.metadata_profiles.healthdcat_r8.rdf_profiles": "euro_health_dcat_ap_r8",
    "ckanext.dcat.metadata_profiles.gdi_current.rdf_profiles": "fairdatapoint_dcat_ap euro_dcat_ap_nl",
}


@pytest.fixture
def harvester():
    instance = DCATRDFHarvester()
    instance._save_gather_error = MagicMock()
    return instance


INSTALLED = {"euro_health_dcat_ap_r8", "fairdatapoint_dcat_ap", "euro_dcat_ap_nl", "euro_dcat_ap_3"}


@pytest.fixture(autouse=True)
def deployment_config():
    with patch("ckanext.dcat.harvesters.rdf.p.toolkit.config", CONFIG), patch(
        "ckanext.dcat.harvesters.rdf.installed_rdf_profiles", lambda: INSTALLED
    ):
        yield


def _job(source_config):
    job = MagicMock()
    job.source.id = "source-id"
    job.source.config = json.dumps(source_config) if source_config is not None else None
    return job


def test_a_source_without_a_profile_is_parsed_with_the_main_profile(harvester):
    assert harvester._source_rdf_profiles(_job(None)) == ["fairdatapoint_dcat_ap", "euro_dcat_ap_nl"]
    assert harvester._source_rdf_profiles(_job({"rdf_format": "text/turtle"})) == [
        "fairdatapoint_dcat_ap",
        "euro_dcat_ap_nl",
    ]


def test_a_source_with_a_metadata_profile_is_parsed_with_its_chain(harvester):
    chain = harvester._source_rdf_profiles(_job({"metadata_profile": "healthdcat_r8"}))

    assert chain == ["euro_health_dcat_ap_r8"]


def test_a_profile_that_is_not_enabled_is_an_error_and_not_a_fallback(harvester):
    from ckanext.dcat.metadata_profiles import MetadataProfileError

    with pytest.raises(MetadataProfileError, match="not enabled"):
        harvester._source_rdf_profiles(_job({"metadata_profile": "retired_profile"}))


def test_the_gather_of_such_a_source_reports_the_error_and_harvests_nothing(harvester):
    job = _job({"metadata_profile": "retired_profile"})

    assert harvester.gather_stage(job) == []

    message, saved_for = harvester._save_gather_error.call_args[0]
    assert "source-id" in message and "retired_profile" in message and saved_for is job


def test_a_source_config_that_names_both_keys_is_rejected_when_it_is_saved(harvester):
    with pytest.raises(ValueError, match="ambiguous"):
        harvester.validate_config(json.dumps({"metadata_profile": "healthdcat_r8", "profile": "euro_dcat_ap_3"}))


def test_a_source_config_with_an_enabled_profile_is_accepted(harvester):
    config = json.dumps({"metadata_profile": "healthdcat_r8"})

    assert harvester.validate_config(config) == config


def test_a_source_config_with_a_profile_that_is_not_enabled_is_rejected(harvester):
    with pytest.raises(ValueError, match="not enabled"):
        harvester.validate_config(json.dumps({"metadata_profile": "retired_profile"}))


def _gathered_error(harvester):
    message, _ = harvester._save_gather_error.call_args[0]
    return message


def test_a_chain_that_is_not_installed_is_reported_and_harvests_nothing(harvester):
    config = {**CONFIG, "ckanext.dcat.metadata_profiles.healthdcat_r8.rdf_profiles": "euro_health_dcat_ap_r9"}
    with patch("ckanext.dcat.harvesters.rdf.p.toolkit.config", config):
        assert harvester.gather_stage(_job({"metadata_profile": "healthdcat_r8"})) == []

    assert "euro_health_dcat_ap_r9" in _gathered_error(harvester) and "not installed" in _gathered_error(harvester)


def test_a_legacy_chain_that_is_not_installed_is_reported_and_harvests_nothing(harvester):
    assert harvester.gather_stage(_job({"profile": "no_such_profile"})) == []

    assert "no_such_profile" in _gathered_error(harvester)


def test_a_parser_that_cannot_load_its_profiles_is_reported_and_harvests_nothing(harvester):
    from ckanext.dcat.exceptions import RDFProfileException

    harvester._get_content_and_type = MagicMock(return_value=("<a> <b> <c> .", "text/turtle"))
    with patch("ckanext.dcat.harvesters.rdf.RDFParser", side_effect=RDFProfileException("Unknown RDF profiles: x")):
        assert harvester.gather_stage(_job(None)) == []

    assert "Unknown RDF profiles: x" in _gathered_error(harvester)


@pytest.mark.parametrize("config, keeps", [(None, False), ({"drop_invalid_values": False}, False), ({"drop_invalid_values": True}, True)])
def test_the_parser_of_a_harvest_keeps_invalid_values_only_for_a_source_that_drops_them(harvester, config, keeps):
    harvester._get_content_and_type = MagicMock(return_value=("<a> <b> <c> .", "text/turtle"))
    with patch("ckanext.dcat.harvesters.rdf.RDFParser") as parser:
        parser.return_value.parse.side_effect = __import__("ckanext.dcat.exceptions", fromlist=["x"]).RDFParserException("stop")
        harvester.gather_stage(_job(config))

    assert parser.call_args.kwargs["keep_invalid_values"] is keeps


@pytest.mark.parametrize("value", ["true", 1, "yes", None, []])
def test_drop_invalid_values_must_be_a_boolean(harvester, value):
    with pytest.raises(ValueError, match="drop_invalid_values"):
        harvester.validate_config(json.dumps({"drop_invalid_values": value}))


@pytest.mark.parametrize("value", [True, False])
def test_drop_invalid_values_accepts_a_boolean(harvester, value):
    config = json.dumps({"drop_invalid_values": value})
    assert harvester.validate_config(config) == config


@pytest.mark.parametrize("config", ["{not json", "[1, 2]", '"text"'])
def test_a_source_config_that_is_not_a_json_object_is_reported_and_harvests_nothing(harvester, config):
    job = MagicMock()
    job.source.id = "source-id"
    job.source.config = config

    assert harvester.gather_stage(job) == []

    assert "source-id" in _gathered_error(harvester) and "config" in _gathered_error(harvester)


def _collected(harvester, items, **kwargs):
    """The datasets ``_parse_and_collect`` stores on harvest objects, as dicts, for items already parsed."""
    harvester._names_taken = []
    source_dataset = MagicMock(owner_org=None, url="http://source")
    stored = []

    def new_object(**fields):
        stored.append(json.loads(fields["content"]))
        return MagicMock(id=f"object-{len(stored)}")

    with patch("ckanext.dcat.harvesters.rdf.HarvestObject", side_effect=new_object):
        harvester._parse_and_collect(items, source_dataset, _job(None), [], **kwargs)
    return stored


def _extra(dataset, key):
    return [extra["value"] for extra in dataset.get("extras", []) if extra["key"] == key]


@pytest.mark.parametrize(
    "source_config, profile",
    [
        (None, "gdi_current"),
        ({"rdf_format": "text/turtle"}, "gdi_current"),
        ({"metadata_profile": "healthdcat_r8"}, "healthdcat_r8"),
        ({"metadata_profile": "gdi_current"}, "gdi_current"),
        ({"profile": "euro_dcat_ap_3"}, None),
    ],
)
def test_the_profile_a_source_is_harvested_with_is_the_one_datasets_are_recorded_with(harvester, source_config, profile):
    assert harvester._source_profile_name(source_config or {}) == profile


def test_a_collected_dataset_records_the_metadata_profile_it_was_harvested_with(harvester):
    stored = _collected(harvester, [{"title": "A", "name": "a", "uri": "http://a"}], metadata_profile="healthdcat_r8")

    assert _extra(stored[0], "metadata_profile") == ["healthdcat_r8"]
    assert _extra(stored[0], "guid") == ["http://a"]


def test_a_profile_the_parser_already_put_on_a_dataset_is_replaced_not_doubled(harvester):
    item = {"title": "A", "name": "a", "uri": "http://a", "extras": [{"key": "metadata_profile", "value": "old"}]}

    stored = _collected(harvester, [item], metadata_profile="healthdcat_r8")

    assert _extra(stored[0], "metadata_profile") == ["healthdcat_r8"]


def test_nothing_is_recorded_when_there_is_no_profile_to_name(harvester):
    stored = _collected(harvester, [{"title": "A", "name": "a", "uri": "http://a"}], metadata_profile=None)

    assert _extra(stored[0], "metadata_profile") == []


def test_a_harvest_records_the_profile_of_its_source_on_every_dataset_and_series(harvester):
    harvester._get_content_and_type = MagicMock(return_value=("<a> <b> <c> .", "text/turtle"))
    harvester._mark_datasets_for_deletion = MagicMock(return_value=[])
    harvester._find_existing_package = MagicMock(return_value=None)
    stored = []

    def new_object(**fields):
        stored.append(json.loads(fields["content"]))
        return MagicMock(id=f"object-{len(stored)}")

    with patch("ckanext.dcat.harvesters.rdf.RDFParser") as parser, patch(
        "ckanext.dcat.harvesters.rdf.HarvestObject", side_effect=new_object
    ), patch("ckanext.dcat.harvesters.rdf.model.Package.get", return_value=MagicMock(owner_org=None, url="http://s")):
        parser.return_value.dataset_series.return_value = [{"title": "S", "name": "s", "uri": "http://s/1"}]
        parser.return_value.datasets.return_value = [{"title": "D", "name": "d", "uri": "http://d/1"}]
        parser.return_value.next_page.return_value = None
        harvester.gather_stage(_job({"metadata_profile": "healthdcat_r8"}))

    assert [_extra(dataset, "metadata_profile") for dataset in stored] == [["healthdcat_r8"], ["healthdcat_r8"]]
