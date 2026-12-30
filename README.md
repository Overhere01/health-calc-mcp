# health-calc-mcp

Four health calculators as MCP tools, and a benchmark that asks whether local AI models get better answers by using them than by doing the math themselves. Everything runs on your own computer through [Ollama](https://ollama.com).

**Explore the results in your browser:** https://overhere01.github.io/health-calc-mcp/

> **Not medical advice.** These are population formulas for adults. They don't fit pregnancy, eating disorders or kidney disease, and one eGFR result is not a diagnosis.

## In plain terms

AI chatbots are good with words but can be unreliable at math. Ask one how many calories you need, and it may use the wrong formula or slip up in the arithmetic, yet still sound confident. It's like asking a well-read friend to do your taxes in their head: they know a lot, but you'd rather they used a calculator.

This project has two parts:

1. **The calculator.** A small add-on that an AI assistant can use during a conversation. The AI handles the conversation, and the calculator does the math: calories burned at rest, calories burned in a full day, how much protein, fat and carbs to eat, and how well the kidneys are filtering, from a blood test result. It turns down input that looks wrong, such as an impossible height.
2. **The test.** AI models running on a laptop answered the same questions twice, once on their own and once with the calculator.

The calculator helped every model, and a small AI with it beat a much larger one without it. It isn't a cure-all: the weakest model often didn't use it properly and gave a wrong number anyway. So the right tool can matter more than a bigger AI, but you still have to check that the AI uses it correctly.

## Results

Think of a math exam taken twice: first with each AI working everything out on its own, then with a health calculator on the desk. The questions were the same both times.

| Model | On its own | With the tools | Median time, own / tools |
| --- | --- | --- | --- |
| `llama3.1:8b` (small, older) | 9 of 40 (23%) | 27 of 40 (68%) | 5.2 s / 1.6 s |
| `qwen3:8b`, thinking off (small, newer) | 27 of 40 (68%) | **40 of 40** (100%) | 6.0 s / 1.9 s |
| `qwen2.5:32b` (large) | 14 of 20 (70%) | **20 of 20** (100%) | 34.0 s / 7.2 s |
| `qwen3:8b`, thinking on | 5 of 8 (63%) | **8 of 8** (100%) | 134.9 s / 21.8 s |

Run on a MacBook Pro (M5 Pro, 64 GB). The thinking row has only 8 questions, so read it as a hint.

### What it means

1. **The right tool mattered more than size.** The small `qwen3:8b` with the calculator got everything right. The large model without it got 70% and took about 18 times as long per question.
2. **The models gave wrong kidney answers without a warning sign.** On their own they got all 27 wrong. They were asked for the 2021 formula, but 20 replies used 141, a number from the 2009 version, and none used the 2021 number, 142. It's like a doctor working from an old textbook: the answer sounds professional, but it's out of date. With the tools, all 27 were right.
3. **Having a tool isn't the same as using it well.** On 9 of 10 macro questions, `llama3.1:8b` never made the call and gave a made-up number. Twice it got the right daily calories from the tool, then multiplied by the activity factor again and made them wrong.
4. **Thinking longer wasn't a fix.** Without the calculator, the thinking model took over 2 minutes on a typical question, and on 3 of 8 it ran out of room before answering.

If an AI product needs exact numbers, give it a calculator, then check that it really uses it. This is a small test, so the pattern is clearer than the exact percentages.

Scores by tool are in [results.md](results.md). To open the dashboard on your own computer, start a local server and go to http://localhost:8000:

```bash
python3 -m http.server
```

## Tools

| Tool | Gives | Formula |
| --- | --- | --- |
| `bmr` | Calories burned at rest | Mifflin-St Jeor ([1990](https://pubmed.ncbi.nlm.nih.gov/2305711/)) |
| `tdee` | Calories burned in a full day | BMR x activity factor (1.2, 1.375, 1.55, 1.725 or 1.9) |
| `macros` | Grams of protein, fat and carbs | Protein per kg, fat as a share of calories, carbs from the rest |
| `egfr` | Kidney filtration estimate | [CKD-EPI 2021](https://www.kidney.org/ckd-epi-creatinine-equation-2021) |

Weight, height and creatinine each carry a unit (`kg`/`lb`, `cm`/`in`, `mg/dL`/`umol/L`), so the model doesn't have to convert pounds. Implausible values, ages under 18 and calorie targets under 1,200 are refused with a reason. The activity factors are common conventions, and other calculators use slightly different ones.

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
```

To use the tools in Claude Desktop or another MCP client, add this to its config, with your own path:

```json
{
  "mcpServers": {
    "health-calc": {
      "command": "uv",
      "args": ["--directory", "/path/to/health-calc-mcp", "run", "python", "server.py"]
    }
  }
}
```

The server stores nothing and makes no network calls. What you type and what the tools return still go to your client's model, which may run in the cloud.

To repeat the benchmark, pull the models in `SETUPS` in [bench.py](bench.py), then:

```bash
uv run python bench.py
```

## How the benchmark works

- **Questions:** up to 40, ten per tool, generated from a fixed seed. Half use pounds and feet, or umol/L. Each names the formula, and the TDEE questions give the activity factor, so the model never has to guess which one is wanted.
- **Two modes:** the same question with no tools ("alone"), and with all four tools from the real MCP server ("tools"), so the model also has to pick the right one.
- **Scoring:** correct means within 1% of the exact value, or within 1 unit. A final answer in `\boxed{}` counts too, because some models end that way whatever they are told.
- **Settings:** temperature 0, one run per question, and a limit of 8,192 tokens per reply.
- **Uneven samples:** slow setups get fewer questions. Compare setups within the same question count.

Every question, tool call and reply is in [results.jsonl](results.jsonl).

## Limits

- The questions are clean and complete. Real users leave out their height or don't know their activity level, and this doesn't test whether a model asks.
- The expected values come from the same `formulas.py` the server uses. The tests check that file against values worked by hand.
- One run per question at temperature 0 doesn't show how much results vary.
