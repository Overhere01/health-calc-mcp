"""Ask local models the same questions with and without the calculator tools, and score the answers.

    uv run python bench.py                      # full run: writes results.jsonl and results.md
    uv run python bench.py --limit 1 --out out  # one question per type, as a check
    uv run python bench.py --report             # rebuild results.md from results.jsonl
"""

import argparse
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

import anyio
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import formulas as f

HERE = Path(__file__).resolve().parent
PER_TYPE = 10
# (label, model, think, questions per type). Slow setups get fewer: hand calculation with thinking
# takes qwen3 1-3 minutes a question.
SETUPS = [
    ("llama3.1:8b", "llama3.1:8b", None, 10),
    ("qwen3:8b", "qwen3:8b", False, 10),
    ("qwen2.5:32b", "qwen2.5:32b", None, 5),
    ("qwen3:8b thinking", "qwen3:8b", True, 2),
]
MAX_ROUNDS = 5  # model turns per question in tools mode
OPTIONS = {"temperature": 0, "seed": 0, "num_ctx": 16384, "num_predict": 8192}
ENDING = " End with one line in the form ANSWER: <number>."
ANSWER = re.compile(r"answer\W*?(-?\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
BOXED = re.compile(r"\\boxed\{\s*(-?\d[\d,]*(?:\.\d+)?)")  # some models end this way whatever they are told


def questions(per_type: int = PER_TYPE) -> list[dict]:
    """The same questions every time. Half use US units (or umol/L), so units have to be handled."""
    rng = random.Random(7)
    out = []

    def add(kind, i, text, key, args, expected):
        out.append({"id": f"{kind}-{i + 1}", "tool": kind, "key": key, "args": args,
                    "expected": round(expected, 2), "question": text + ENDING})

    for kind in ("bmr", "tdee", "macros", "egfr"):
        for i in range(PER_TYPE):
            us = i % 2 == 1
            sex, age = rng.choice(["male", "female"]), rng.randint(20, 78)
            who = f"{age}-year-old {'man' if sex == 'male' else 'woman'}"
            if us:
                weight, height = rng.randint(115, 260), rng.randint(60, 76)
                kg, cm = weight * f.LB_TO_KG, height * f.IN_TO_CM
                w_text, h_text = f"{weight} lb", f"{height // 12} ft {height % 12} in"
            else:
                weight, height = rng.randint(50, 120), rng.randint(150, 195)
                kg, cm = weight, height
                w_text, h_text = f"{weight} kg", f"{height} cm"
            w_args = {"weight": weight, "weight_unit": "lb" if us else "kg"}
            body = {"sex": sex, "age": age, **w_args, "height": height, "height_unit": "in" if us else "cm"}
            if kind == "bmr":
                add(kind, i, f"Using the Mifflin-St Jeor equation, what is the BMR in kcal/day of a {who} who weighs "
                    f"{w_text} and is {h_text} tall?", "bmr_kcal_per_day", body, f.bmr(sex, age, kg, cm))
            elif kind == "tdee":
                level = rng.choice(list(f.ACTIVITY))
                add(kind, i, f"Using the Mifflin-St Jeor equation and the {level.replace('_', ' ')} activity factor "
                    f"({f.ACTIVITY[level]}), what is the TDEE in kcal/day of a {who} who weighs {w_text} and is "
                    f"{h_text} tall?", "tdee_kcal_per_day", body | {"activity": level}, f.tdee(sex, age, kg, cm, level))
            elif kind == "macros":
                kcal, protein, fat = rng.randrange(1900, 3300, 50), rng.choice([1.2, 1.4, 1.6, 1.8]), rng.choice([20, 25, 30, 35])
                add(kind, i, f"Someone who weighs {w_text} eats {kcal} kcal a day, with {protein} g of protein per kg of "
                    f"body weight and {fat}% of calories from fat. The rest is carbohydrate. How many grams of "
                    f"carbohydrate is that per day?", "carbs_g",
                    {"calories": kcal, **w_args, "protein_g_per_kg": protein, "fat_percent": fat},
                    f.macros(kcal, kg, protein, fat)["carbs_g"])
            else:
                mg = rng.randint(50, 350) / 100
                value = round(mg * f.UMOL_L_PER_MG_DL) if us else mg
                mg = value / f.UMOL_L_PER_MG_DL if us else mg
                unit = "umol/L" if us else "mg/dL"
                add(kind, i, f"Using the 2021 CKD-EPI creatinine equation, what is the eGFR in mL/min/1.73 m2 of a {who} "
                    f"with a serum creatinine of {value} {unit}?", "egfr_ml_min_1_73m2",
                    {"sex": sex, "age": age, "creatinine": value, "creatinine_unit": unit}, f.egfr(sex, age, mg))
    return [q for q in out if int(q["id"].split("-")[1]) <= per_type]


def parse_answer(text: str) -> float | None:
    found = ANSWER.findall(text) or BOXED.findall(text)
    return float(found[-1].replace(",", "")) if found else None


def is_correct(got: float | None, expected: float) -> bool:
    """Within 1%, or within 1 unit so that rounding a small number is never an error."""
    return got is not None and abs(got - expected) <= max(1, 0.01 * abs(expected))


async def ask(client: ollama.AsyncClient, session: ClientSession, tools: list | None, setup: tuple, q: dict) -> dict:
    label, model, think, _ = setup
    messages = [{"role": "user", "content": q["question"]}]
    calls, start = [], time.perf_counter()
    for _ in range(MAX_ROUNDS if tools else 1):
        reply = await client.chat(model=model, messages=messages, tools=tools, think=think, options=OPTIONS)
        messages.append(reply.message)
        if not reply.message.tool_calls:
            break
        for call in reply.message.tool_calls:
            args = dict(call.function.arguments)
            try:
                result = await session.call_tool(call.function.name, args)
                error, data = bool(result.is_error), result.structured_content
                content = "\n".join(c.text for c in result.content if c.type == "text")
            except Exception as e:  # e.g. a tool name the model made up; it gets the error like a client would show
                error, data, content = True, None, str(e)
            calls.append({"name": call.function.name, "args": args, "error": error, "result": data})
            messages.append({"role": "tool", "tool_name": call.function.name, "content": content})
    text = reply.message.content or ""
    got = parse_answer(text)
    return {
        "model": label, "mode": "tools" if tools else "alone", "id": q["id"], "type": q["tool"],
        "question": q["question"], "expected": q["expected"], "answer": got, "correct": is_correct(got, q["expected"]),
        "tool_correct": any(c["name"] == q["tool"] and c["result"] and is_correct(c["result"].get(q["key"]), q["expected"])
                            for c in calls),
        "cut_off": reply.done_reason == "length", "seconds": round(time.perf_counter() - start, 1),
        "calls": calls, "reply": text,
    }


async def run(limit: int, out: Path) -> None:
    out.mkdir(exist_ok=True)
    client = ollama.AsyncClient()
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                 for t in (await session.list_tools()).tools]
        with (out / "results.jsonl").open("w") as fh:
            for setup in SETUPS:
                await client.generate(model=setup[1], options=OPTIONS | {"num_predict": 1})  # load it, so timing is fair
                for mode in (None, tools):
                    for q in questions(min(limit, setup[3])):
                        row = await ask(client, session, mode, setup, q)
                        fh.write(json.dumps(row) + "\n")
                        fh.flush()
                        print(f"{setup[0]:17} {row['mode']:5} {row['id']:9} {'ok ' if row['correct'] else 'BAD'} "
                              f"got={row['answer']} want={row['expected']} {row['seconds']}s", flush=True)


def report(out: Path) -> None:
    path = out / "results.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for r in rows:  # score from the saved replies, so a scoring fix never needs the models again
        r["answer"] = parse_answer(r["reply"])
        r["correct"] = is_correct(r["answer"], r["expected"])
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    groups = {(m, mode): [r for r in rows if r["model"] == m and r["mode"] == mode]
              for m in dict.fromkeys(r["model"] for r in rows) for mode in ("alone", "tools")}
    groups = {k: v for k, v in groups.items() if v}

    def score(rs):
        return f"{sum(r['correct'] for r in rs)}/{len(rs)}"

    kinds = list(dict.fromkeys(r["type"] for r in rows))
    lines = ["# Results", "", "Correct means within 1% of the exact value, or within 1 unit.", "",
             "| Model | Mode | Correct | " + " | ".join(kinds) + " | Median error | Median seconds |",
             "| --- " * (len(kinds) + 5) + "|"]
    for (m, mode), rs in groups.items():
        errs = [abs(r["answer"] - r["expected"]) / r["expected"] * 100 for r in rs if r["answer"] is not None]
        by_kind = " | ".join(score([r for r in rs if r["type"] == k]) for k in kinds)
        err = f"{statistics.median(errs):.1f}%" if errs else "n/a"
        lines.append(f"| {m} | {mode} | **{score(rs)}** | {by_kind} | {err} | {statistics.median(r['seconds'] for r in rs):.1f} |")
    lines += ["", "## Why answers with tools were wrong", "",
              "| Model | Never called a tool | Tool never gave the right value | Right value, wrong final answer |",
              "| --- | --- | --- | --- |"]
    for (m, mode), rs in groups.items():
        if mode == "tools":
            bad = [r for r in rs if not r["correct"]]
            none = sum(not r["calls"] for r in bad)
            lost = sum(r["tool_correct"] for r in bad)
            lines.append(f"| {m} | {none} | {len(bad) - none - lost} | {lost} |")
    lines += ["", f"Replies with no readable answer: {sum(r['answer'] is None for r in rows)}. "
              f"Replies cut off at the length limit: {sum(r['cut_off'] for r in rows)}.", ""]
    (out / "results.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=PER_TYPE, help="at most this many questions per type")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--report", action="store_true", help="only rebuild results.md")
    a = ap.parse_args()
    if not a.report:
        anyio.run(run, a.limit, a.out)
    report(a.out)
