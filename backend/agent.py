"""MetroLink's assistant: a minimal LangGraph agent on a local Ollama model.

The graph is a tool loop with one check:

    START -> agent -> tools -> agent -> ... -> END
               |
               +--> nudge -> agent    (once, if it talks about the network before using a tool)

The model either answers or asks for tools, and ToolNode runs them and hands back the results.
The model knows the network only through the tools in backend/tools.py, which can only read.
Before an answer is returned, every finding, policy, advisory and config-line reference in it is
checked against what the tools actually returned.
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx
import ollama
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from backend.models import AssistantResponse, Citation, ToolTrace
from backend.store import AuditStore
from backend.tools import build_tools

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
# Ollama's default context window is small, and once tool results overflow it Ollama silently
# drops the start of the prompt, system prompt included.
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
# After this many rounds of tool calls the model has to answer with what it has.
MAX_TOOL_ROUNDS = 4

SYSTEM_PROMPT = """\
You answer questions about MetroLink's network audit. MetroLink runs six Cisco IOS-XR routers: \
PE1 and PE2 at the edge and P1 to P4 in the core, in Bengaluru, Hyderabad and Chennai, joined by \
links L1 to L7.

- Get every fact from the tools, and call the ones you need before answering. A finding is a \
place where a router breaks a policy; list_findings gives each finding's evidence, risk and fix.
- If a tool finds nothing, call it again with other arguments instead of guessing.
- Answer from the tool results only. Don't add risks, commands or advice of your own.
- After each fact, cite the reference the tool printed in square brackets before it, copied \
exactly. Never cite anything else.
- If no tool returns anything relevant, say that MetroLink's audit data doesn't cover the question.
- You are read-only. If asked to change, apply or push configuration, say you can't, then call \
list_findings and give the suggested fix it returns, for an engineer to review. Never offer to \
apply anything.
- If asked what you can do, say you answer questions about MetroLink's findings, policies, router \
configs, inventory, topology and link failures, citing the audit data.
- Keep answers short, and use a Markdown list when there are several items.
- Quote config lines exactly as the tool printed them, line numbers included, in a code block. \
Don't rewrite them as a diff."""

# Sent back to the model when its first reply talks about the network without using a tool.
NUDGE = (
    "Answer from the tools: call the one that covers the question, then answer again. If the "
    "question isn't about MetroLink's network, repeat your answer."
)

LINE_REF = re.compile(r"\b([\w-]+\.txt):(\d+)(?:-(\d+))?")
THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


class AssistantUnavailable(RuntimeError):
    """Ollama can't answer, for instance because it isn't running. The message says what to do."""


def build_graph(model: BaseChatModel, tools: list[BaseTool], network_terms: re.Pattern[str]) -> CompiledStateGraph:
    """The agent graph drawn in the module docstring. network_terms spots replies about the network."""
    model_with_tools = model.bind_tools(tools)

    def agent(state: MessagesState) -> dict[str, Any]:
        rounds = sum(1 for m in state["messages"] if isinstance(m, AIMessage) and m.tool_calls)
        llm = model_with_tools if rounds < MAX_TOOL_ROUNDS else model
        return {"messages": [llm.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])]}

    def nudge(state: MessagesState) -> dict[str, Any]:
        return {"messages": [HumanMessage(NUDGE)]}

    def route(state: MessagesState) -> str:
        messages = state["messages"]
        if messages[-1].tool_calls:
            return "tools"
        unchecked = sum(isinstance(m, AIMessage) for m in messages) == 1 and not any(
            isinstance(m, ToolMessage) for m in messages
        )
        return "nudge" if unchecked and network_terms.search(messages[-1].text) else END

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("nudge", nudge)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, ["tools", "nudge", END])
    graph.add_edge("tools", "agent")
    graph.add_edge("nudge", "agent")
    return graph.compile()


class NetworkAgent:
    """Answers engineers' questions from the audit data and says where each fact came from."""

    def __init__(self, store: AuditStore, model: BaseChatModel | None = None) -> None:
        self.model_name = OLLAMA_MODEL if model is None else getattr(model, "model", type(model).__name__)
        if model is None:
            model = ChatOllama(
                model=OLLAMA_MODEL,
                base_url=OLLAMA_BASE_URL,
                temperature=0,
                num_ctx=OLLAMA_NUM_CTX,
                client_kwargs={"timeout": 300},
            )
        # Router, link and site names, or a code block: a reply with these talks about the network.
        names = [*store.devices, *(link.link_id for link in store.links), *{d.site for d in store.devices.values()}]
        network_terms = re.compile(r"```|\b(?:" + "|".join(map(re.escape, names)) + r")\b")
        self.graph = build_graph(model, build_tools(store), network_terms)
        prefixes = "|".join(sorted({rule["id"].split("-")[0] for rule in store.rules_doc["rules"]}))
        # Finding, advisory and policy ids, such as F-003, ADV-SPOF-PE2 and RTG-001.
        self.id_ref = re.compile(rf"\b(?:F-\d+|ADV(?:-[A-Z0-9]+)+|(?:{prefixes})-\d+)\b")

    def status(self) -> dict[str, Any]:
        """Whether Ollama is running and has the model, for the health endpoint."""
        client = ollama.Client(host=OLLAMA_BASE_URL, timeout=2)
        try:
            pulled = {m.model for m in client.list().models}
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError):
            return {"model": OLLAMA_MODEL, "ready": False, "problem": _not_running()}
        finally:
            client.close()
        if OLLAMA_MODEL not in pulled and f"{OLLAMA_MODEL}:latest" not in pulled:
            return {"model": OLLAMA_MODEL, "ready": False, "problem": _not_pulled(OLLAMA_MODEL)}
        return {"model": OLLAMA_MODEL, "ready": True, "problem": None}

    def ask(self, question: str) -> AssistantResponse:
        try:
            messages = self.graph.invoke({"messages": [HumanMessage(question)]})["messages"]
        except httpx.TimeoutException as exc:
            raise AssistantUnavailable(f"{self.model_name} took more than 5 minutes to answer.") from exc
        except (ConnectionError, httpx.HTTPError) as exc:
            raise AssistantUnavailable(_not_running()) from exc
        except ollama.ResponseError as exc:
            if exc.status_code == 404:
                raise AssistantUnavailable(_not_pulled(self.model_name)) from exc
            raise AssistantUnavailable(f"Ollama couldn't run {self.model_name}: {exc.error}") from exc

        answer = THINKING.sub("", messages[-1].text).strip() or "The model returned an empty answer. Try asking again."
        results = {m.tool_call_id: m for m in messages if isinstance(m, ToolMessage)}
        traces = [
            ToolTrace(tool=call["name"], arguments=call["args"], summary=_first_line(results.get(call["id"])))
            for m in messages
            if isinstance(m, AIMessage)
            for call in m.tool_calls
        ]
        sources = list({(c.type, c.ref): c for m in results.values() for c in m.artifact or []}.values())
        unverified = self._unverified(answer, "\n".join(m.text for m in results.values()), sources)
        return AssistantResponse(
            answer=answer,
            model=self.model_name,
            grounded=bool(sources) and not unverified,
            citations=sources,
            tool_traces=traces,
            unverified_refs=unverified,
        )

    def _unverified(self, answer: str, tool_text: str, sources: list[Citation]) -> list[str]:
        """References in the answer that no tool result contains."""
        known = set(self.id_ref.findall(tool_text))
        missing = [ref for ref in self.id_ref.findall(answer) if ref not in known]
        shown = {
            (m[1], n)
            for c in sources
            if c.type == "config" and (m := LINE_REF.fullmatch(c.ref))
            for n in range(int(m[2]), int(m[3] or m[2]) + 1)
        }
        for m in LINE_REF.finditer(answer):
            if any((m[1], n) not in shown for n in range(int(m[2]), int(m[3] or m[2]) + 1)):
                missing.append(m[0])
        return list(dict.fromkeys(missing))


def _first_line(result: ToolMessage | None) -> str:
    return result.text.splitlines()[0] if result is not None and result.text else "No result"


def _not_running() -> str:
    return f"Ollama isn't running at {OLLAMA_BASE_URL}. Start it with `ollama serve`."


def _not_pulled(model: str) -> str:
    return f"Ollama doesn't have the model {model}. Download it with `ollama pull {model}`."
