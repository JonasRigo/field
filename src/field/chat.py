"""Pydantic AI agent using Field's guarded, loopback-only llama.cpp transport."""

import json, re, sys
from pydantic_ai import Agent, UsageLimits
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.capabilities import ProcessHistory
from . import controller, server
from .memory import Memory, compact
from .computing import calculator, python_snippet
from .inference import obj
from .ranking import clean

SYSTEM = """You are Field, an offline assistant. Choose an action and supply its input as content.
For factual knowledge and follow-ups choose wiki_search with a standalone English question, resolving pronouns from history. For arithmetic choose calculator with only an expression. For running simple Python choose python_snippet with Python source, no fences. For conversation, memory recall, writing and coding advice choose reply with a direct answer. Never claim access to files, network or devices. Never give medical advice. Use history as context only. Return JSON with action and content."""


def route(client, history, question, tools):
    messages = [
        dict(role="user" if i % 2 == 0 else "assistant", content=m.parts[0].content)
        for i, m in enumerate(history)
    ]
    while True:
        prompt = [
            dict(role="system", content=SYSTEM),
            *messages,
            dict(role="user", content=question),
        ]
        rendered = client.post(
            "/apply-template", dict(messages=prompt, add_generation_prompt=True)
        )["prompt"]
        if client.count(rendered) <= 3100:
            break
        if not messages:
            raise ValueError("Question exceeds context window")
        del messages[:2]
    schema = obj(
        action={"type": "string", "enum": ["reply", *tools]}, content={"type": "string"}
    )
    decision = json.loads(client.complete(prompt, schema, 600))
    action = decision["action"]
    content = decision["content"]
    if (
        action not in ["reply", *tools]
        or not isinstance(content, str)
        or not content.strip()
    ):
        raise ValueError("Invalid local response")
    return action, clean(content)


class Chat:
    def __init__(self, db, room="main", start=server.start):
        self.memory = Memory(db, room)
        self.db = db
        self.start = start
        self.agent = Agent(
            FunctionModel(self.model, model_name="field-local"),
            capabilities=[ProcessHistory(compact)],
            retries=0,
        )
        self.agent.tool_plain(self.wiki_search)
        self.agent.tool_plain(self.calculator)
        self.agent.tool_plain(self.python_snippet)

    async def calculator(self, expression: str) -> str:
        """Calculate an arithmetic expression."""
        return calculator(expression)

    async def python_snippet(self, code: str) -> str:
        """Run Python in a limited, isolated interpreter."""
        return "Python\n" + code + "\nResult\n" + python_snippet(code)

    async def wiki_search(self, question: str) -> str:
        """Search the installed Wikipedia archive and synthesize a cited answer."""
        claims = []
        turn = controller.run(self.db, question, "ask", start=self.start, reply=claims)
        if not turn or turn.mode == "emergency":
            self.private = True
            return "Source reader only."
        self.displayed = True
        if not turn.ordered:
            return "No matching Wikipedia evidence."
        ids = " ".join(f"E{i+1}={key}" for i, key in enumerate(turn.ordered[:3]))
        return "\n".join(claims or ["See original passages."]) + "\n" + ids

    async def model(self, messages, info):
        part = messages[-1].parts[-1]
        if isinstance(part, ToolReturnPart):
            return ModelResponse(parts=[TextPart(str(part.content))])
        question = part.content
        cmd, _, body = question.partition(" ")
        forced = {
            "/wiki": "wiki_search",
            "/calc": "calculator",
            "/py": "python_snippet",
        }
        if cmd in forced:
            action, content = forced[cmd], body
        elif re.fullmatch(r"[\d\s()+*/%.-]+", question) and re.search(r"\d", question):
            action, content = "calculator", question
        else:
            action, content = route(
                self.start(),
                messages[:-1],
                question,
                [t.name for t in info.function_tools],
            )
        if action == "reply":
            return ModelResponse(parts=[TextPart(content)])
        arg = {
            "wiki_search": "question",
            "calculator": "expression",
            "python_snippet": "code",
        }[action]
        return ModelResponse(parts=[ToolCallPart(action, {arg: content})])

    def send(self, q):
        q = clean(q).strip()
        self.private = False
        self.displayed = False
        if not q or len(q) > 4096:
            raise ValueError("Use 1 to 4096 characters.")
        safety_text = q
        if re.search(
            r"(?i)\b(code|coding|programming|python|javascript|debug|sql|function|algorithm)\b",
            q,
        ):
            safety_text = re.sub(r"(?i)\bhelp\b", "", q)
        if controller.danger.search(safety_text) and not q.startswith(
            ("/py ", "/calc ")
        ):
            controller.run(self.db, q.removeprefix("/wiki "), "emergency")
            return ""
        result = self.agent.run_sync(
            q,
            message_history=self.memory.history(q),
            usage_limits=UsageLimits(request_limit=2, tool_calls_limit=1),
        )
        output = clean(result.output)
        if not self.private:
            self.memory.save(q, output)
        return "" if self.displayed else output


HELP = """/wiki question   cited local answer     /search terms   excerpts only
/calc 3*(5+2)    arithmetic             /py sum(range(10))   Python
/history         last ten turns         /room name      switch or create
/forget yes      delete this room       /quit           leave chat
Use /py alone for multiline input. End with a line containing only a dot."""


def tui(db, room="main"):
    from prompt_toolkit import PromptSession, print_formatted_text
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.completion import WordCompleter
    from prompt_toolkit.history import DummyHistory

    if not re.fullmatch(r"[\w-]{1,32}", room):
        raise ValueError("Use a short room name.")
    chat = Chat(db, room)
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    if tty:
        session = PromptSession(
            history=DummyHistory(),
            complete_while_typing=False,
            completer=WordCompleter(
                [
                    "/wiki",
                    "/calc",
                    "/py",
                    "/search",
                    "/room",
                    "/forget",
                    "/history",
                    "/help",
                    "/quit",
                ],
                sentence=True,
            ),
            bottom_toolbar=lambda: f" {chat.memory.room}   •   saved locally   /help   Ctrl-D exit ",
        )
        print_formatted_text(HTML("<b><ansicyan>FIELD</ansicyan></b>  ·  offline chat"))
    print(
        "Chat saves messages locally. /forget yes deletes this room. /help for commands."
    )

    def show(n):
        for i, m in enumerate(chat.memory.history(recent=n)):
            print(("You  " if i % 2 == 0 else "Field  ") + clean(m.parts[0].content))

    show(2)
    while True:
        try:
            q = (
                session.prompt(HTML("<ansicyan><b>You › </b></ansicyan>"))
                if tty
                else input("You › ")
            ).strip()
            if not q:
                continue
            if q in ("/quit", "/exit"):
                break
            if q == "/help":
                print(HELP)
                continue
            if q == "/history":
                show(10)
                continue
            if q.startswith("/forget"):
                if q == "/forget yes":
                    chat.memory.clear()
                    print("Room cleared.")
                else:
                    print("Confirm with /forget yes")
                continue
            if re.fullmatch(r"/room [\w-]{1,32}", q):
                chat.memory = Memory(db, q.split()[1])
                print("Room", chat.memory.room)
                show(2)
                continue
            if q.startswith("/search "):
                controller.run(db, q[8:], "search")
                continue
            if q == "/py":
                print("Enter Python. Finish with a dot on its own line.")
                lines = []
                while (line := input("… ")) != ".":
                    lines.append(line)
                    if sum(map(len, lines)) > 4096:
                        raise ValueError("Snippet too long.")
                q = "/py " + "\n".join(lines)
            if q.startswith("/") and not q.startswith(("/wiki ", "/calc ", "/py ")):
                print(HELP)
                continue
            print("Field › ", end="", flush=True)
            out = chat.send(q)
            if out:
                print(out)
        except EOFError:
            break
        except KeyboardInterrupt:
            print("\nCancelled.")
        except Exception as exc:
            print(
                "Turn failed.",
                (
                    clean(str(exc))[:180]
                    if type(exc) in (RuntimeError, ValueError, TimeoutError)
                    else type(exc).__name__
                ),
            )
