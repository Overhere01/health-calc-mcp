# Results

Correct means within 1% of the exact value, or within 1 unit.

| Model | Mode | Correct | bmr | tdee | macros | egfr | Median error | Median seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| llama3.1:8b | alone | **9/40** | 4/10 | 3/10 | 2/10 | 0/10 | 34.9% | 5.2 |
| llama3.1:8b | tools | **27/40** | 9/10 | 7/10 | 1/10 | 10/10 | 0.0% | 1.6 |
| qwen3:8b | alone | **27/40** | 10/10 | 7/10 | 10/10 | 0/10 | 0.1% | 6.0 |
| qwen3:8b | tools | **40/40** | 10/10 | 10/10 | 10/10 | 10/10 | 0.0% | 1.9 |
| qwen2.5:32b | alone | **14/20** | 4/5 | 5/5 | 5/5 | 0/5 | 0.0% | 34.0 |
| qwen2.5:32b | tools | **20/20** | 5/5 | 5/5 | 5/5 | 5/5 | 0.0% | 7.2 |
| qwen3:8b thinking | alone | **5/8** | 2/2 | 2/2 | 1/2 | 0/2 | 0.0% | 134.9 |
| qwen3:8b thinking | tools | **8/8** | 2/2 | 2/2 | 2/2 | 2/2 | 0.0% | 21.8 |

## Why answers with tools were wrong

| Model | Never called a tool | Tool never gave the right value | Right value, wrong final answer |
| --- | --- | --- | --- |
| llama3.1:8b | 9 | 2 | 2 |
| qwen3:8b | 0 | 0 | 0 |
| qwen2.5:32b | 0 | 0 | 0 |
| qwen3:8b thinking | 0 | 0 | 0 |

Replies with no readable answer: 4. Replies cut off at the length limit: 4.
