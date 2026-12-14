"""Application-only checks. Bibliography cannot change scientific records."""
import json
import re
from datetime import date
from pathlib import Path

import pytest
from registry import PAGES


def registry():
    return json.loads(Path(__file__).with_name("literature.json").read_text("utf8"))


SECTION = "https://openstax.org/books/university-physics-volume-1/pages/14-1-fluids-density-and-pressure"
METHODS = {"definition", "operational_rule", "project_derivation", "foundational_theory"}
# Source identities and approved associations, independent of the display text.
REVIEWED = {
    "fridrikh-2003": ("10.1103/PhysRevLett.90.144502", "12731920", "M05.ratio"),
    "xue-2019": ("10.1021/acs.chemrev.8b00593", "30916938", "M01.loading M05.field M05.ratio"),
    "li-2023": ("10.3390/membranes13030257", "36984644", "M08.void M11.entry M13.delta"),
    "miller-chou-2003": ("10.1016/S0079-6700(03)00045-5", None, "M03.active M03.readiness"),
    "mckee-2004": ("10.1021/ma035689h", None, "M01.wt M01.wv"),
    "taylor-1964": ("10.1098/rspa.1964.0151", None, "M05.field"),
    "bhattacharjee-2010": ("10.1063/1.3277018", None, "M05.ratio"),
    "matulevicius-2014": ("10.1155/2014/859656", None,
        "M07.predicted_mass M07.weighed_mass M07.predicted_basis M07.basis M07.thickness"),
    "zander-2016": ("10.3390/ma9040247", "28773380", "M08.void"),
    "franken-1987": ("10.1016/S0376-7388(00)80288-4", None, "M11.entry M11.ramp"),
    "young-1805": ("10.1098/rstl.1805.0005", None, "M11.entry"),
    "zhang-2020": ("10.1039/C9RA06022G", "35497713", "M13.delta"),
    "openstax-2016": (None, None, "M11.head M11.ramp"),
}


def required(record, *names):
    for name in names:
        assert isinstance(record.get(name), str) and record[name].strip(), name


def check_publication(s, dois):
    required(s, "publisher", "citation", "url", "discovery", "volume")
    assert isinstance(s.get("authors"), list) and s["authors"]
    assert all(isinstance(a, str) and a.strip() for a in s["authors"])
    assert type(s.get("year")) is int and str(s["year"]) == s["source_id"].split("-")[-1]
    assert s["metadata_status"] == "verified"
    doi = s.get("doi")
    if s["kind"] == "paper":
        required(s, "doi", "journal")
        assert re.fullmatch(r"10\.[0-9]{4,9}/[A-Za-z0-9][A-Za-z0-9._();-]*(?:\/[A-Za-z0-9][A-Za-z0-9._();-]*)*", doi)
        assert doi.casefold() not in dois, "duplicate DOI"
        dois.add(doi.casefold())
        assert s["url"] == "https://doi.org/" + doi
        assert s["access"] == "metadata_only" and s["isbn"] is None
        assert s["evidence"].split(" · ")[0] == "https://api.crossref.org/works/" + doi
        if s["pmid"]:
            assert re.fullmatch("[1-9][0-9]+", s["pmid"])
            assert "https://pubmed.ncbi.nlm.nih.gov/" + s["pmid"] + "/" in s["evidence"]
        assert bool(s.get("article_number")) != bool(s.get("pages"))
        if s["source_id"] != "young-1805":
            required(s, "issue")
        issue = f"({s['issue']})" if s.get("issue") else ""
        tail = f"{s['journal']}, {s['volume']}{issue}, {s['pages'] or s['article_number']}."
    else:
        assert s["kind"] == "textbook" and s["isbn"] == "9781938168277"
        assert doi is None and s["url"] == SECTION and SECTION in s["evidence"]
        assert s["access"] == "section_checked"
        tail = f"{s['publisher']}. §14.1, Fluids, Density, and Pressure. ISBN {s['isbn']}."
    assert s["citation"] == (
        f"{', '.join(s['authors'])} ({s['year']}). {s['title']}. {tail} {s['url']}"
    )


def validate(data):
    assert data["schema"] == "1.1.0"
    sources, dois, publications = {}, set(), set()
    for source in data["sources"]:
        key = source["source_id"]
        assert re.fullmatch("[a-z0-9-]+", key) and key not in sources
        sources[key] = source
        required(source, "evidence", "title", "review_date", "notes", "rights")
        assert date.fromisoformat(source["review_date"]) <= date(2026, 12, 12)
        if source["kind"] in METHODS:
            assert source["access"] == source["metadata_status"] == "not_applicable"
            assert all(source.get(f) is None for f in (
                "doi", "authors", "url", "year", "journal", "pmid", "isbn", "citation"))
        else:
            check_publication(source, dois)
            publications.add(key)
    assert publications == set(REVIEWED)
    for key, (doi, pmid, _) in REVIEWED.items():
        assert (sources[key]["doi"], sources[key]["pmid"]) == (doi, pmid)

    pairs, bases, contexts = set(), set(), set()
    for link in data["links"]:
        model, key = link["model_id"], link["source_id"]
        assert key in sources and model in PAGES and (model, key) not in pairs
        pairs.add((model, key))
        card = PAGES[model]["card"]
        assert link["card_version"] == card["version"]
        kind = sources[key]["kind"]
        status = link["equation_status"]
        # Metadata or a confirmed section heading never certifies a source equation.
        assert link["original_expression"] is None and link["checked_evidence"] is None
        if key in publications:
            required(link, "relationship")
            contexts.add((model, key))
        if key in publications and key != "fridrikh-2003":
            foundation = key in {"young-1805", "openstax-2016"}
            assert link["role"] == ("foundational_reference" if foundation else "related_research")
            assert status == "context_only" and link["original_locator"] is None
            assert "implemented_expression" not in link
            assert link.get("section_locator") == (
                "§14.1 · Fluids, Density, and Pressure" if kind == "textbook" else None)
            continue
        bases.add(model)
        assert link["implemented_expression"] == card["equation"]
        assert link["card_reference"] == card["reference"]
        assert link["assumptions"] == card["assumptions"]
        required(link, "adaptation", "validity", "context")
        assert link.get("section_locator") is None
        if kind == "paper":
            assert model == "M05.ratio" and status == "card_attribution_only"
            assert link["original_locator"] == "Eq. 3 (card attribution)"
            assert link["role"] == "formula_origin"
        else:
            assert link["original_locator"] is None
            definition = kind in {"operational_rule", "definition"}
            assert status == ("operational_definition" if definition else "foundational_derivation")
            assert link["role"] == ("operational_definition" if definition else "derivation_basis")
    assert bases == set(PAGES) and len(PAGES) == 17
    assert {s for _, s in pairs} == set(sources)
    assert ("M11.ramp", "pressure-steps") in pairs
    assert ("M11.ramp", "hydrostatic") in pairs
    assert contexts == {(m, key) for key, (_, _, ids) in REVIEWED.items() for m in ids.split()}


def test_coverage_and_exact_cards():
    validate(registry())


@pytest.mark.parametrize("fault", [
    "duplicate", "repeat_link", "missing", "broken", "unknown", "drift", "locator",
    "false_check", "unsafe_url", "lookalike", "unverified_expression", "promotion",
    "duplicate_doi", "wrong_source", "wrong_role", "false_locator", "context_check",
    "false_metadata", "book_redirect", "malformed", "userinfo", "query", "port",
    "fragment", "version", "swapped_pmid", "missing_context", "wrong_year",
])
def test_invalid_registry(fault):
    data = registry()
    links = data["links"]
    sources = {s["source_id"]: s for s in data["sources"]}
    paper = sources["fridrikh-2003"]
    ratio = next(s for s in links if s["source_id"] == "fridrikh-2003")
    context = next(s for s in links if s["source_id"] == "li-2023")
    if fault == "duplicate":
        data["sources"].append(paper)
    elif fault == "repeat_link":
        links.append(links[0])
    elif fault == "missing":
        links.pop(0)
    elif fault == "broken":
        links[0]["source_id"] = "unknown"
    elif fault == "unknown":
        links[0]["model_id"] = "M00.unlisted"
    elif fault == "drift":
        links[0]["implemented_expression"] = "other"
    elif fault == "locator":
        ratio["original_locator"] = None
    elif fault == "false_check":
        ratio.update(equation_status="full_text_checked", original_locator=None)
    elif fault == "unsafe_url":
        paper["url"] = "javascript:void(0)"
    elif fault == "lookalike":
        paper["url"] = "https://doi.org.invalid/" + paper["doi"]
    elif fault == "unverified_expression":
        ratio["original_expression"] = "unsupported"
    elif fault == "promotion":
        paper["access"] = "full_text_reviewed"
    elif fault == "duplicate_doi":
        sources["li-2023"]["doi"] = paper["doi"].swapcase()
    elif fault == "wrong_source":
        context["model_id"] = "M01.loading"
    elif fault == "wrong_role":
        context["role"] = "formula_origin"
    elif fault == "false_locator":
        context["section_locator"] = "unsupported"
    elif fault == "context_check":
        context["equation_status"] = "full_text_checked"
    elif fault == "false_metadata":
        sources["xue-2019"]["evidence"] = "unchecked"
    elif fault == "book_redirect":
        sources["openstax-2016"]["url"] = SECTION.replace(".org/", ".org.invalid/")
    elif fault == "malformed":
        paper["doi"] = "10.1103/../invalid"
        paper["url"] = "https://doi.org/" + paper["doi"]
    elif fault == "userinfo":
        paper["url"] = "https://doi.org@invalid.example/" + paper["doi"]
    elif fault == "query":
        paper["url"] += "?x=1"
    elif fault == "port":
        paper["url"] = paper["url"].replace(".org/", ".org:443/")
    elif fault == "fragment":
        paper["url"] += "#title"
    elif fault == "version":
        context["card_version"] = "2.0.0"
    elif fault == "swapped_pmid":
        paper["pmid"] = sources["li-2023"]["pmid"]
    elif fault == "missing_context":
        links.remove(context)
    elif fault == "wrong_year":
        paper["year"] = 2023
    with pytest.raises(AssertionError, match="duplicate DOI" if fault == "duplicate_doi" else None):
        validate(data)


@pytest.mark.parametrize("name", [
    "title", "authors", "year", "journal", "volume", "issue", "pages", "doi", "pmid",
    "url", "review_date", "evidence", "citation", "metadata_status",
])
def test_missing_metadata(name):
    data = registry()
    xue = next(s for s in data["sources"] if s["source_id"] == "xue-2019")
    xue[name] = None
    with pytest.raises(AssertionError):
        validate(data)


def test_offline_bibliography(monkeypatch):
    import socket

    def blocked(*args, **kwargs):
        pytest.fail("Offline bibliography attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    data = registry()
    validate(data)
    publications = {s["source_id"]: s for s in data["sources"] if s.get("citation")}
    for model in PAGES:
        assert any(l["model_id"] == model and l["source_id"] in publications for l in data["links"])
