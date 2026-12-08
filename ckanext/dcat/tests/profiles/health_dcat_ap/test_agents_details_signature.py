"""
The agent readers of the health profiles must accept the keyword arguments of the base ``_agents_details``.

Upstream ckanext-dcat (since 2026-10-30) calls ``self._agents_details(agent, PROV.actedOnBehalfOf,
_visited=..., _depth=...)`` for every agent it reads. An override that only takes ``(subject, predicate)``
raises a ``TypeError`` on the first agent. The base class of this fork does not call itself yet, so the
test stands in for it with a base method of the upstream shape; that keeps the overrides compatible with
a later sync of upstream without needing it.
"""
import pytest
from rdflib import PROV, Graph, URIRef
from rdflib.namespace import DCTERMS as DCT
from rdflib.namespace import FOAF

from ckanext.dcat.processors import RDFParser
from ckanext.dcat.profiles import RDFProfile

TTL = """
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix prov: <http://www.w3.org/ns/prov#> .

<http://example.org/dataset> a dcat:Dataset ;
    dct:title "Dataset" ;
    dct:publisher <http://example.org/org-a>, <http://example.org/org-b> .
<http://example.org/org-a> a foaf:Organization ; foaf:name "Org A" ;
    prov:actedOnBehalfOf <http://example.org/parent> .
<http://example.org/org-b> a foaf:Organization ; foaf:name "Org B" .
<http://example.org/parent> a foaf:Organization ; foaf:name "Parent" ;
    prov:actedOnBehalfOf <http://example.org/org-a> .
"""


def _upstream_shaped_agents_details(self, subject, predicate, _visited=None, _depth=0):
    """What the upstream base class does: read the agents and recurse through prov:actedOnBehalfOf."""
    agents = []
    if _depth >= 5:
        return agents
    visited = _visited or frozenset()
    for agent in self.g.objects(subject, predicate):
        if agent in visited:
            continue
        details = {
            "uri": str(agent) if isinstance(agent, URIRef) else "",
            "name": self._object_value(agent, FOAF.name),
            "email": "",
            "url": "",
            "type": "",
            "identifier": "",
        }
        acted = self._agents_details(agent, PROV.actedOnBehalfOf, _visited=visited | {agent}, _depth=_depth + 1)
        if acted:
            details["actedOnBehalfOf"] = acted
        agents.append(details)
    return agents


@pytest.fixture
def upstream_shaped_base(monkeypatch):
    monkeypatch.setattr(RDFProfile, "_agents_details", _upstream_shaped_agents_details)


@pytest.mark.parametrize(
    "profiles",
    [
        ["euro_dcat_ap_2", "euro_health_dcat_ap"],
        ["euro_dcat_ap_2", "euro_health_dcat_ap", "euro_health_dcat_ap_r8"],
    ],
    ids=["gdi_current", "r8"],
)
def test_the_overrides_accept_the_arguments_of_the_base_method(upstream_shaped_base, profiles):
    parser = RDFParser(profiles=profiles)
    parser.g = Graph().parse(data=TTL, format="turtle")

    # the whole parse no longer raises ...
    (dataset,) = list(parser.datasets())
    assert dataset["title"] == "Dataset"

    # ... and the last profile of the chain pairs every agent with its own node
    profile = parser._profiles[-1](parser.g)
    agents = profile._agents_details(URIRef("http://example.org/dataset"), DCT.publisher)

    assert {agent["name"] for agent in agents} == {"Org A", "Org B"}
    org_a = next(agent for agent in agents if agent["name"] == "Org A")
    assert [parent["name"] for parent in org_a["actedOnBehalfOf"]] == ["Parent"]
