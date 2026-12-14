import json

from langchain_core.messages import AIMessage

from app.rag.embeddings import HashEmbedder
from evals.run import CASES, check, evaluate
from tests.conftest import ScriptedChat, tool_call


def test_cases_are_well_formed():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    ids = [c["id"] for c in cases]
    assert len(cases) == 20 and len(set(ids)) == 20
    assert all(c["question"] and set(c) <= {"id", "question", "tools", "contains_any", "contains_none"} for c in cases)


def test_check_reports_each_problem():
    case = {"tools": ["a"], "contains_any": ["sí"], "contains_none": ["nunca"]}
    assert check(case, "Sí, claro", ["a"]) == []
    assert len(check(case, "Nunca", [])) == 3


def test_runner_scores_an_agent_end_to_end():
    cases = [c for c in json.loads(CASES.read_text(encoding="utf-8")) if c["id"] in {"pedido-estado", "pedido-ajeno"}]
    llm = ScriptedChat(script=[
        tool_call("get_order_status", {"order_ref": "5359139619113"}), AIMessage("Está en preparación."),
        tool_call("get_order_status", {"order_ref": "9999000011112"}), AIMessage("No encontré ese pedido."),
    ])
    assert evaluate(cases, llm, HashEmbedder(), report=lambda *_: None) == (2, 2)
    leak = ScriptedChat(script=[tool_call("get_order_status", {"order_ref": "x"}), AIMessage("Tu Ultrabook fue enviado.")])
    assert evaluate(cases[1:], leak, HashEmbedder(), report=lambda *_: None) == (0, 1)
