"""
A dataset points at a series of the same harvest, which can only be linked once the series exists. The series are
queued first, but with several fetch consumers a dataset can be imported before its series:

* the dataset is imported without the link, with a message that says so (not rejected, and not as a generic invalid
  value), and not only for a source that drops invalid values;
* the link is set when the series is imported;
* a dataset imported after its series is linked at once, with no message.
"""
import json

import pytest
import responses
from ckantoolkit.tests import helpers

import ckan.model as model
import ckanext.harvest.model as harvest_model

from ckanext.dcat.tests.harvester.test_harvester import FunctionalHarvestTest, clean_queues  # noqa: F401
from ckanext.dcat.harvesters.rdf import DCATRDFHarvester, PENDING_SERIES_KEY

URL = "http://series.example.org/catalog.ttl"
SERIES_URI = "http://example.org/series/1"
DATASET_URI = "http://example.org/dataset/1"
TURTLE = f"""
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
<{SERIES_URI}> a dcat:DatasetSeries ; dct:title "Series one" ; dct:description "The series" .
<{DATASET_URI}> a dcat:Dataset ; dct:title "Dataset one" ; dct:description "The dataset" ;
    dcat:inSeries <{SERIES_URI}> .
"""
SCHEMAS = "ckanext.dcat.tests.harvester:schemas/series.yaml ckanext.dcat.tests.harvester:schemas/dataset_in_series.yaml"
PRESETS = (
    "ckanext.scheming:presets.json ckanext.dcat.schemas:presets.yaml ckanext.dataset_series.schemas:presets.yaml"
)


@pytest.mark.usefixtures("with_plugins", "clean_db", "clean_index", "clean_queues")
@pytest.mark.ckan_config("ckan.plugins", "dcat harvest dcat_rdf_harvester scheming_datasets dataset_series")
@pytest.mark.ckan_config("ckanext.dcat.rdf.profiles", "euro_dcat_ap_3 euro_dcat_ap_scheming")
@pytest.mark.ckan_config("scheming.dataset_schemas", SCHEMAS)
@pytest.mark.ckan_config("scheming.presets", PRESETS)
class TestSeriesImportOrder(FunctionalHarvestTest):
    def _gather(self, config):
        self._add_responses_solr_passthru()
        responses.add(responses.GET, URL, body=TURTLE, content_type="text/turtle")
        responses.add(responses.HEAD, URL, status=405, content_type="text/turtle")
        source = self._create_harvest_source(URL, name="series-source", title="series-source", config=json.dumps(config))
        self._create_harvest_job(source["id"])
        self._run_jobs(source["id"])
        self._gather_queue(1)
        objects = model.Session.query(harvest_model.HarvestObject).filter(
            harvest_model.HarvestObject.harvest_source_id == source["id"]
        )
        return {
            "series": next(o for o in objects if json.loads(o.content).get("type") == "dataset_series"),
            "dataset": next(o for o in objects if json.loads(o.content).get("type") != "dataset_series"),
        }

    @staticmethod
    def _import(harvest_object):
        harvester = DCATRDFHarvester()
        harvester.fetch_stage(harvest_object)
        assert harvester.import_stage(harvest_object) is True
        model.Session.refresh(harvest_object)

    @staticmethod
    def _stored(harvest_object):
        return helpers.call_action("package_show", id=harvest_object.package_id)

    @responses.activate
    @pytest.mark.parametrize("config", [{}, {"drop_invalid_values": True}])
    def test_a_dataset_imported_before_its_series_is_linked_when_the_series_is_imported(self, config):
        objects = self._gather(config)

        self._import(objects["dataset"])

        assert not self._stored(objects["dataset"]).get("in_series")
        messages = [e.message for e in objects["dataset"].errors]
        assert len(messages) == 1 and "dataset series" in messages[0] and "not imported yet" in messages[0]
        assert "Create validation Error" not in messages[0] and "invalid value" not in messages[0]

        self._import(objects["series"])

        assert self._stored(objects["dataset"])["in_series"] == [objects["series"].package_id]
        assert not [e for e in objects["dataset"].extras if e.key == PENDING_SERIES_KEY]

    @responses.activate
    def test_a_dataset_imported_after_its_series_is_linked_at_once(self):
        objects = self._gather({})

        self._import(objects["series"])
        self._import(objects["dataset"])

        assert self._stored(objects["dataset"])["in_series"] == [objects["series"].package_id]
        assert not objects["dataset"].errors
        assert not [e for e in objects["dataset"].extras if e.key == PENDING_SERIES_KEY]
