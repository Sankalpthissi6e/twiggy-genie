"""Genie's steps, as a LangGraph graph.

    start -> think <-> use_tools
               |   (nudge: it said "added" but did not add, so it must try again, once)
             preview -> wait_for_yes (the graph pauses here) -> place -> end
                              |                                   |
                              +-> start (the user asked for       +-> wait_for_yes (second yes)
                                  a change instead)
"""

import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt

from backend.agent.limits import claims_added, claims_an_order, is_no, is_vague, is_yes, read_limits
from backend.agent.models import Brain
from backend.agent.prompt import instructions, shorten
from backend.agent.twiggy import Refused, Twiggy

MAX_THINKING = 8     # AI calls in one turn
HISTORY = 12         # earlier messages the AI can see
SEEN = 20            # dishes it can remember


class State(TypedDict, total=False):
    message: str             # what the user just said
    history: list[dict]      # earlier messages, as plain text
    work: list               # AI and tool messages of this turn only
    avoid: list[str]         # allergens said in the chat, kept for the whole chat
    veg: bool                # "I am vegetarian" said in the chat
    max_total: int | None    # "under 300"
    seen: list[str]          # dishes from recent searches, with their ids
    cart: dict
    changed: bool            # the cart changed in this turn, or the user wants to check out
    asked: bool              # the last answer was a question
    must_ask: bool           # nothing to search for, so Genie may only ask
    thinking: int
    spoken: str              # what the user was shown of the AI's last answer
    false_promise: bool      # it said "added" without adding anything
    nudged: bool             # it was already sent back once in this turn
    pending: dict | None     # the confirmation that waits for a yes
    last_order: str | None


EMPTY: State = {"history": [], "avoid": [], "veg": False, "max_total": None, "seen": [],
                "cart": {}, "asked": False, "pending": None, "last_order": None}


@dataclass
class Turn:
    """Things that belong to one request and are never saved."""
    twiggy: Twiggy
    brain: Brain
    tools: list[dict]
    emit: Any                                  # sends an event to the web app
    usage: dict = field(default_factory=lambda: {"tokens": 0, "cost_usd": 0.0, "models": [],
                                                  "attempts": []})
    tool_calls: int = 0
    tool_seconds: float = 0.0

    async def use(self, tool: str, **arguments) -> dict:
        """Calls a tool and shows it in the trace."""
        self.tool_calls += 1
        number = self.tool_calls
        self.emit("tool_call", {"id": number, "tool": tool, "arguments": arguments})
        began = time.monotonic()
        try:
            result = await self.twiggy.call(tool, **arguments)
        except Refused as no:
            self.emit("tool_result", {"id": number, "ok": False, "summary": no.body["message"]})
            raise
        finally:
            self.tool_seconds += time.monotonic() - began
        summary = "Preview ready" if tool == "preview_order" else \
            result["message"] if tool == "place_order" else \
            f"Total ₹{result['total']}" if tool == "view_cart" else \
            shorten(tool, result)[1]
        self.emit("tool_result", {"id": number, "ok": True, "summary": summary})
        return result

    def say(self, text: str) -> None:
        self.emit("token", {"text": text})


class Speaker:
    """Passes the AI's words on, sentence by sentence, but drops claims that are not true."""

    def __init__(self, say, has_order: bool, has_dishes: bool):
        self.say, self.has_order, self.has_dishes = say, has_order, has_dishes
        self.waiting, self.said, self.false_promise = "", "", False

    def allowed(self, sentence: str) -> bool:
        if not self.has_dishes and claims_added(sentence):
            self.false_promise = True
            return False
        return self.has_order or not claims_an_order(sentence)

    def hear(self, text: str, last: bool = False) -> None:
        self.waiting += text
        *ready, self.waiting = re.split(r"(?<=[.!?\n])(?=\s)", self.waiting)
        if last:
            ready, self.waiting = [*ready, self.waiting], ""
        for sentence in ready:
            if sentence and self.allowed(sentence):
                self.said += sentence
                self.say(sentence)


def _remember(state: State, reply: str) -> list[dict]:
    new = [{"role": "user", "text": state["message"]}, {"role": "genie", "text": reply}]
    return (state["history"] + new)[-HISTORY:]


async def start(state: State, runtime: Runtime[Turn]) -> dict:
    state = {**EMPTY, **state}
    said = read_limits(state["message"])
    cart = await runtime.context.use("view_cart")
    return {**state, "work": [], "thinking": 0, "changed": False, "nudged": False, "pending": None,
            "avoid": sorted({*state["avoid"], *said["avoid"]}),
            "veg": state["veg"] or said["veg"],
            "max_total": said["max_total"] or state["max_total"],
            "cart": cart,
            # Code decides whether to ask or act. The AI only chooses the words of the question.
            "must_ask": is_vague(state["message"]) and not state["asked"] and not cart["lines"]}


async def think(state: State, runtime: Runtime[Turn]) -> dict:
    turn = runtime.context
    earlier = [(HumanMessage if h["role"] == "user" else AIMessage)(h["text"])
               for h in state["history"]]
    speaker = Speaker(turn.say, has_order=bool(state["last_order"]),
                      has_dishes=bool(state["cart"].get("lines")))
    answer, used = await turn.brain.think(
        [SystemMessage(instructions(state)), *earlier, HumanMessage(state["message"]),
         *state["work"]], [] if state["must_ask"] else turn.tools, speaker.hear,
        turn.usage["attempts"])
    speaker.hear("", last=True)
    turn.usage["tokens"] += used["tokens"]
    turn.usage["cost_usd"] += used["cost_usd"]
    turn.usage["models"].append(used["model"])
    return {"work": state["work"] + [answer], "thinking": state["thinking"] + 1,
            "spoken": speaker.said.strip(),
            "false_promise": speaker.false_promise and not answer.tool_calls}


def after_think(state: State) -> Literal["use_tools", "nudge", "preview", "finish"]:
    if state["work"][-1].tool_calls and state["thinking"] < MAX_THINKING:
        return "use_tools"
    if state["false_promise"] and not state["nudged"] and not state["must_ask"]:
        return "nudge"
    return "preview" if state["changed"] and state["cart"].get("lines") else "finish"


def nudge(state: State) -> dict:
    note = HumanMessage("Note from the app: you said you added a dish, but the cart is still empty. "
                        "Search if needed, then call add_to_cart now.")
    return {"work": state["work"] + [note], "nudged": True}


async def use_tools(state: State, runtime: Runtime[Turn]) -> dict:
    turn, new = runtime.context, {**state}
    results = []
    allowed = {tool["function"]["name"] for tool in turn.tools}
    for call in state["work"][-1].tool_calls:
        name, arguments = call["name"], {k: v for k, v in call["args"].items() if v is not None}
        if name not in allowed:
            text = "There is no such tool."
        elif name == "preview_order":
            new["changed"] = True
            text = "The app will show the preview next." if new["cart"].get("lines") \
                else "The cart is empty."
        else:
            if name in ("search_restaurants", "get_menu", "add_to_cart"):
                # Limits from the chat are added here, so the AI cannot forget them.
                said = arguments.get("avoid_allergens") or []
                new["avoid"] = sorted({*new["avoid"], *(str(word).lower() for word in said)})
                if new["avoid"]:
                    arguments["avoid_allergens"] = new["avoid"]
                if new["veg"]:
                    arguments["veg_only"] = True
            try:
                result = await turn.use(name, **arguments)
                text, _, seen = shorten(name, result)
                new["seen"] = list(dict.fromkeys(seen + new["seen"]))[:SEEN]
                if name == "add_to_cart":
                    new["cart"], new["changed"] = result, True
                    turn.emit("cart_changed", result)
                    if new["max_total"] and result["total"] > new["max_total"]:
                        text += (f"\nThis is above the user's limit of ₹{new['max_total']}. "
                                 "Choose something cheaper or tell the user.")
            except Refused as no:
                text = f"Refused: {no.body['message']} {no.body['suggestion']}"
        results.append(ToolMessage(text, tool_call_id=call["id"], name=name))
    return {**new, "work": state["work"] + results}


async def finish(state: State, runtime: Runtime[Turn]) -> dict:
    reply = state["spoken"]
    if not reply:  # the AI ran out of steps, or said only something false
        reply = "Sorry, I could not work that out. Could you say it another way?"
        runtime.context.say(reply)
    return {"history": _remember(state, reply), "work": [], "asked": "?" in reply}


def _preview_text(preview: dict, max_total: int | None) -> str:
    dishes = ", ".join(f"{x['quantity']} x {x['name']}" for x in preview["lines"])
    text = (f"Your order from {preview['restaurant_name']}: {dishes}. Total ₹{preview['total']}, "
            f"arriving in about {preview['eta_min']} minutes at {preview['address']}.")
    if max_total and preview["total"] > max_total:
        text += f" This is above the ₹{max_total} you asked for."
    return " ".join([text, *preview["warnings"]]) + " Shall I place this order? (yes / no)"


async def preview(state: State, runtime: Runtime[Turn]) \
        -> Command[Literal["wait_for_yes", "__end__"]]:
    """Always written by code, so the price and address can never be made up."""
    turn = runtime.context
    before = state["spoken"] if state["work"] else ""
    try:
        result = await turn.use("preview_order")
    except Refused as no:
        text = f"{no.body['message']} {no.body['suggestion']}"
        turn.say("\n\n" + text)
        return Command(goto=END, update={"history": _remember(state, text), "work": []})
    text = _preview_text(result, state["max_total"])
    turn.emit("preview", result)
    turn.say("\n\n" + text)
    return Command(goto="wait_for_yes", update={
        "history": _remember(state, f"{before}\n{text}".strip()), "work": [], "asked": False,
        "pending": {"id": result["confirmation_id"]}})


async def wait_for_yes(state: State, runtime: Runtime[Turn]) \
        -> Command[Literal["place", "start", "__end__"]]:
    answer = interrupt("Waiting for the user's yes")  # the graph sleeps here between messages
    if is_yes(answer):
        return Command(goto="place", update={"message": answer})
    if is_no(answer):
        text = "Okay, nothing is ordered. Your cart is saved. Would you like to change something?"
        runtime.context.say(text)
        update = {"message": answer, "pending": None}
        return Command(goto=END, update={**update, "history": _remember({**state, **update}, text)})
    return Command(goto="start", update={"message": answer, "pending": None})


async def place(state: State, runtime: Runtime[Turn]) \
        -> Command[Literal["wait_for_yes", "preview", "__end__"]]:
    """The only place where an order can happen. The AI is not involved."""
    turn = runtime.context
    try:
        result = await turn.use("place_order", confirmation_id=state["pending"]["id"])
    except Refused as no:
        turn.say(no.body["message"])
        if no.body["code"] in ("CONFIRMATION_EXPIRED", "CART_CHANGED"):
            turn.say(" Here is a fresh preview.")
            return Command(goto="preview", update={"pending": None})
        return Command(goto=END, update={"pending": None,
                                         "history": _remember(state, no.body["message"])})
    if result["status"] == "NEEDS_SECOND_CONFIRMATION":
        text = (result["message"].split(" Nothing is ordered yet.")[0]
                + " Nothing is ordered yet. Are you sure you want to place it? (yes / no)")
        turn.say(text)
        turn.emit("confirm_again", {"total": result["total"]})
        return Command(goto="wait_for_yes", update={"history": _remember(state, text),
                                                    "pending": {"id": result["confirmation_id"]}})
    turn.emit("order_placed", result)
    turn.emit("cart_changed", await turn.use("view_cart"))
    turn.say(result["message"])
    return Command(goto=END, update={
        "history": _remember(state, result["message"]), "pending": None, "max_total": None,
        "last_order": result["order_id"]})


def build():
    graph = StateGraph(State, context_schema=Turn)
    for step in (start, think, use_tools, nudge, finish, preview, wait_for_yes, place):
        graph.add_node(step.__name__, step)
    graph.add_edge(START, "start")
    graph.add_edge("start", "think")
    graph.add_conditional_edges("think", after_think)
    graph.add_edge("use_tools", "think")
    graph.add_edge("nudge", "think")
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=MemorySaver())


genie = build()


async def answer(message: str, thread: str, turn: Turn) -> None:
    """Runs one message. If the graph is waiting for a yes, the message is the answer to that."""
    config = {"configurable": {"thread_id": thread}, "recursion_limit": 40}
    waiting = (await genie.aget_state(config)).interrupts
    await genie.ainvoke(Command(resume=message) if waiting else {"message": message},
                        config, context=turn)
