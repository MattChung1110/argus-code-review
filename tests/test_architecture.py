from codereview.graph.architecture import (
    build_module_graph, cycle_findings, find_cycles, to_cytoscape,
)
from codereview.parsing.python_parser import parse_python


def _graph():
    a = parse_python("app/db.py", "from app import service\n")
    b = parse_python("app/service.py", "from app import db\n")
    c = parse_python("app/util.py", "import os\n")
    return build_module_graph([a, b, c])


def test_module_graph_and_cycles():
    g = _graph()
    assert g.has_edge("app.db", "app.service") and g.has_edge("app.service", "app.db")
    assert "os" not in g.nodes
    cycles = find_cycles(g)
    assert cycles == [["app.db", "app.service"]]
    fs = cycle_findings(g, cycles)
    assert len(fs) == 1 and fs[0].rule_id == "ARCH001"
    assert fs[0].snippet == "app.db -> app.service"


def test_to_cytoscape_marks_cycle_edges_and_risk():
    g = _graph()
    data = to_cytoscape(g, find_cycles(g), risk={"app.db": 7.0})
    ids = {n["data"]["id"] for n in data["nodes"]}
    assert {"app.db", "app.service", "app.util", "pkg:app"} <= ids
    edge = next(e for e in data["edges"] if e["data"]["source"] == "app.db")
    assert edge["data"]["cycle"] is True
    node = next(n for n in data["nodes"] if n["data"]["id"] == "app.db")
    assert node["data"]["risk"] == 7.0 and node["data"]["parent"] == "pkg:app"
