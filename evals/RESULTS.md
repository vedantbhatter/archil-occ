| Model | Mode | Trials | Head correct | Tasks committed | First-try commits | Attempts per task | Wall s | Speedup vs serial | Exec calls | LLM cost $ |
|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 45.2 ± 2.9 | - | 28 ± 1 | 0.081 ± 0.007 |
| anthropic/claude-sonnet-5.5 | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 13.9 ± 3.3 | 3.25x | 28 ± 2 | 0.080 ± 0.007 |
| anthropic/claude-sonnet-5.5 | strict | 5 | 60% [23, 88] | 92% [75, 98] | 20% [9, 39] | 2.68 ± 0.14 | 44.1 ± 1.7 | 1.02x | 64 ± 3 | 0.227 ± 0.012 |
| anthropic/claude-sonnet-5.5 | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 30.7 ± 1.5 | 1.47x | 44 ± 1 | 0.145 ± 0.007 |
| deepseek/deepseek-v4.1-flash | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 52.7 ± 7.6 | - | 43 ± 5 | 0.006 ± 0.001 |
| deepseek/deepseek-v4.1-flash | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 12.5 ± 1.4 | 4.22x | 40 ± 3 | 0.005 ± 0.001 |
| deepseek/deepseek-v4.1-flash | strict | 5 | 20% [4, 62] | 84% [65, 94] | 20% [9, 39] | 2.68 ± 0.14 | 47.3 ± 8.3 | 1.11x | 102 ± 2 | 0.014 ± 0.001 |
| deepseek/deepseek-v4.1-flash | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 36.4 ± 3.8 | 1.45x | 60 ± 4 | 0.008 ± 0.001 |
| openai/gpt-5.6-terra | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 41.8 ± 2.3 | - | 29 ± 1 | 0.056 ± 0.004 |
| openai/gpt-5.6-terra | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 12.5 ± 2.2 | 3.34x | 30 ± 2 | 0.054 ± 0.004 |
| openai/gpt-5.6-terra | strict | 5 | 20% [4, 62] | 84% [65, 94] | 20% [9, 39] | 2.80 ± 0.00 | 45.9 ± 10.1 | 0.91x | 75 ± 1 | 0.177 ± 0.016 |
| openai/gpt-5.6-terra | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 32.6 ± 3.4 | 1.28x | 46 ± 1 | 0.084 ± 0.004 |
| qwen/qwen4-35b-a3b | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 43.2 ± 6.6 | - | 37 ± 8 | 0.002 ± 0.001 |
| qwen/qwen4-35b-a3b | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 13.7 ± 7.1 | 3.14x | 35 ± 7 | 0.002 ± 0.001 |
| qwen/qwen4-35b-a3b | strict | 5 | 40% [12, 77] | 88% [70, 96] | 20% [9, 39] | 2.64 ± 0.21 | 37.0 ± 6.7 | 1.17x | 80 ± 5 | 0.005 ± 0.001 |
| qwen/qwen4-35b-a3b | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 29.3 ± 3.7 | 1.47x | 52 ± 3 | 0.003 ± 0.000 |
| z-ai/glm-5.3 | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 79.2 ± 27.8 | - | 51 ± 9 | 0.022 ± 0.006 |
| z-ai/glm-5.3 | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 28.7 ± 15.6 | 2.76x | 53 ± 7 | 0.029 ± 0.010 |
| z-ai/glm-5.3 | strict | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 2.60 ± 0.18 | 101.6 ± 25.7 | 0.78x | 124 ± 11 | 0.071 ± 0.019 |
| z-ai/glm-5.3 | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 71.9 ± 34.2 | 1.10x | 76 ± 7 | 0.055 ± 0.019 |

Proportions show a 95% Wilson interval; means show a 95% t-interval half-width.

Failed acceptance checks (count of trials):
- anthropic/claude-sonnet-5.5 / write-only: api-docs x5
- anthropic/claude-sonnet-5.5 / strict: api-docs x1, discount x1
- deepseek/deepseek-v4.1-flash / write-only: api-docs x5
- deepseek/deepseek-v4.1-flash / strict: api-docs x1, discount x2, tax x1
- openai/gpt-5.6-terra / write-only: api-docs x5
- openai/gpt-5.6-terra / strict: api-docs x2, discount x2
- qwen/qwen4-35b-a3b / write-only: api-docs x5
- qwen/qwen4-35b-a3b / strict: api-docs x2, restock x1
- z-ai/glm-5.3 / write-only: api-docs x5

Trials that errored (excluded): deepseek/deepseek-v4.1-flash/serial x1
