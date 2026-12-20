from __future__ import annotations

import os
import re
import socket
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_ollama import ChatOllama

import backend.app as app_module
from backend.agent import NUDGE, NetworkAgent
from backend.app import app, store
from backend.tools import build_tools

FRONTEND_BUILT = (app_module.FRONTEND_DIST / "index.html").is_file()


class ScriptedModel(BaseChatModel):
    """Stands in for the Ollama model: replays fixed replies, so the agent loop runs offline."""

    replies: list[AIMessage]
    prompts: list[list[BaseMessage]] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:
        return self

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self.prompts.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])

    @property
    def _llm_type(self) -> str:
        return "scripted"


def calls(name: str, **args: Any) -> AIMessage:
    """A model reply that asks for one tool."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}])


def run_tool(name: str, **args: Any) -> ToolMessage:
    tool = next(t for t in build_tools(store) if t.name == name)
    return tool.invoke({"type": "tool_call", "id": "test", "name": name, "args": args})


class TestMetroLinkAudit(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_exact_six_compliance_findings(self) -> None:
        findings = store.findings
        rule_ids = sorted(f.rule_id for f in findings)
        self.assertEqual(
            rule_ids,
            ["NET-001", "NET-002", "OPS-001", "RES-001", "RTG-001", "SEC-001"],
        )

        by_rule = {f.rule_id: f for f in findings}
        self.assertEqual(by_rule["SEC-001"].affected_devices, ["PE2"])
        self.assertEqual(by_rule["RTG-001"].affected_devices, ["PE1"])
        self.assertEqual(by_rule["RES-001"].affected_devices, ["P2"])
        self.assertEqual(by_rule["OPS-001"].affected_devices, ["P4"])
        self.assertEqual(by_rule["NET-001"].affected_devices, ["P1", "P3"])
        self.assertEqual(by_rule["NET-001"].link_id, "L4")
        self.assertEqual(by_rule["NET-002"].affected_devices, ["P3", "P4"])

    def test_evidence_line_numbers_present(self) -> None:
        by_rule = {f.rule_id: f for f in store.findings}
        # PE2 telnet line must be captured with exact line number
        sec_ev = by_rule["SEC-001"].evidence[0]
        self.assertEqual(sec_ev.config_file, "PE2.txt")
        self.assertTrue(len(sec_ev.line_numbers) >= 1)
        self.assertIn("telnet", sec_ev.lines[0])

    def test_advisories_detect_pe2_spof(self) -> None:
        adv_ids = [a.advisory_id for a in store.advisories]
        self.assertIn("ADV-SPOF-PE2", adv_ids)
        self.assertIn("ADV-MGMT-REDUNDANCY", adv_ids)
        self.assertIn("ADV-CRYPTO-MD5", adv_ids)

    def test_what_if_l7_isolates_pe2(self) -> None:
        resp = self.client.get("/api/simulate/link/L7")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["isolated_devices"], ["PE2"])
        self.assertEqual(data["disconnected_pair_count"], 5)

    def test_what_if_l4_reroutes_without_isolation(self) -> None:
        resp = self.client.get("/api/simulate/link/L4")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["isolated_devices"], [])
        self.assertGreater(data["affected_pair_count"], 0)

    @unittest.skipUnless(FRONTEND_BUILT, "frontend not built: cd frontend && npm run build")
    def test_frontend_served(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("MetroLink Network Compliance", resp.text)
        bundle = re.search(r'src="(/assets/[^"]+\.js)"', resp.text)
        self.assertIsNotNone(bundle, "index.html should load the built JS bundle")
        self.assertEqual(self.client.get(bundle.group(1)).status_code, 200)

    def test_build_hint_when_frontend_not_built(self) -> None:
        with tempfile.TemporaryDirectory() as empty:
            with mock.patch.object(app_module, "FRONTEND_DIST", Path(empty)):
                resp = self.client.get("/")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("npm run build", resp.text)


class TestAssistant(unittest.TestCase):
    """The LangGraph agent and its tools, with a scripted model in place of Ollama."""

    def ask(self, *replies: AIMessage) -> tuple[Any, ScriptedModel]:
        model = ScriptedModel(replies=list(replies), prompts=[])
        response = NetworkAgent(store, model=model).ask("question")
        self.assertEqual(model.replies, [], "the agent should use every scripted reply")
        return response, model

    def test_tools_quote_sources_with_references(self) -> None:
        telnet = run_tool("read_config", device="pe2", search="telnet")
        self.assertIn("[PE2.txt:25]", telnet.content)
        self.assertIn("25 | telnet vrf default ipv4 server", telnet.content)
        self.assertEqual([c.ref for c in telnet.artifact], ["PE2.txt:25"])

        absent = run_tool("read_config", device="PE1", search="maximum-prefix")
        self.assertIn("doesn't have it", absent.content)

        chennai = run_tool("get_inventory", site="Chennai")
        self.assertEqual([c.ref for c in chennai.artifact], ["inventory.csv (P3)", "inventory.csv (P4)"])

        p2 = run_tool("get_topology", device="P2")
        self.assertEqual([c.ref for c in p2.artifact], ["topology.csv (L3)", "topology.csv (L5)", "topology.csv (L7)"])
        self.assertIn("PE2 would lose every path", p2.content)

        self.assertIn("PE2 is cut off", run_tool("simulate_link_failure", link_id="l7").content)
        self.assertIn("[SEC-001]", run_tool("get_policies", policy="telnet").content)

        tilfa = run_tool("list_findings", policy="TI-LFA")  # A keyword finds the policy, RES-001.
        self.assertEqual([c.ref for c in tilfa.artifact], ["F-001", "P2.txt:68-75"])

    def test_answer_carries_the_sources_and_tool_calls(self) -> None:
        response, _ = self.ask(
            calls("get_inventory", site="Chennai"),
            AIMessage("P3 and P4 are in Chennai [inventory.csv (P3)] [inventory.csv (P4)]."),
        )
        self.assertTrue(response.grounded)
        self.assertEqual([c.ref for c in response.citations], ["inventory.csv (P3)", "inventory.csv (P4)"])
        self.assertEqual([(t.tool, t.arguments) for t in response.tool_traces], [("get_inventory", {"site": "Chennai"})])
        self.assertEqual(response.unverified_refs, [])

    def test_references_no_tool_returned_are_flagged(self) -> None:
        response, _ = self.ask(
            calls("read_config", device="PE2", search="telnet"),
            AIMessage("Telnet is on [PE2.txt:25]; see [F-009] and [PE2.txt:40-41]."),
        )
        self.assertFalse(response.grounded)
        self.assertEqual(response.unverified_refs, ["F-009", "PE2.txt:40-41"])

    def test_network_claim_without_tools_is_sent_back_once(self) -> None:
        response, model = self.ask(
            AIMessage("Remove `line vty 0 4` on PE2."),
            calls("list_findings", device="PE2"),
            AIMessage("Telnet is enabled on PE2 [F-004], at [PE2.txt:25]."),
        )
        self.assertEqual(model.prompts[1][-1], HumanMessage(NUDGE))
        self.assertTrue(response.grounded)
        self.assertEqual(response.answer, "Telnet is enabled on PE2 [F-004], at [PE2.txt:25].")

    def test_out_of_scope_answer_is_not_grounded(self) -> None:
        response, _ = self.ask(AIMessage("MetroLink's audit data doesn't cover the question."))
        self.assertFalse(response.grounded)
        self.assertEqual((response.citations, response.tool_traces), ([], []))

    def test_api_answers_through_the_agent(self) -> None:
        agent = NetworkAgent(store, model=ScriptedModel(replies=[
            calls("get_topology", device="P2"),
            AIMessage("P2 has links L3, L5 and L7 [topology.csv (L7)]."),
        ]))
        with mock.patch.object(app_module, "assistant", agent):
            body = TestClient(app).post("/api/assistant/ask", json={"question": "What is connected to P2?"}).json()
        self.assertTrue(body["grounded"])
        self.assertEqual(body["tool_traces"][0]["tool"], "get_topology")

    def test_api_explains_when_ollama_is_not_running(self) -> None:
        with socket.socket() as probe:  # A port nothing listens on.
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        agent = NetworkAgent(store, model=ChatOllama(model="qwen2.5:7b", base_url=f"http://127.0.0.1:{port}"))
        with mock.patch.object(app_module, "assistant", agent):
            resp = TestClient(app).post("/api/assistant/ask", json={"question": "Which devices are in Chennai?"})
        self.assertEqual(resp.status_code, 503)
        self.assertIn("ollama serve", resp.json()["detail"])

    @unittest.skipUnless(os.getenv("METROLINK_LIVE_LLM"), "set METROLINK_LIVE_LLM=1 to ask the real Ollama model")
    def test_live_model_grounds_the_primer_questions(self) -> None:
        agent = NetworkAgent(store)
        for question in (
            "Which devices are non-compliant, and what should I fix first?",
            "Why is the TI-LFA finding risky?",
            "What's connected to P2, and which links would be affected if it failed?",
            "Show me the config lines that caused the finding on PE1.",
            "Which devices are in Chennai?",
        ):
            with self.subTest(question=question):
                response = agent.ask(question)
                self.assertTrue(response.grounded, response.answer)
                self.assertTrue(response.citations)
        self.assertFalse(agent.ask("What is the weather in Mumbai today?").grounded)


if __name__ == "__main__":
    unittest.main()
