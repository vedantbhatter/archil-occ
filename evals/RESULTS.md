| Scenario | Model | Mode | Trials | Head correct | Tasks committed | First-try commits | Attempts per task | Wall s | Speedup vs serial | Exec calls | LLM cost $ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mono | anthropic/claude-sonnet-5.5 | serial | 5 | 100% [57, 100] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 64.1 ± 1.4 | - | 38 ± 1 | 0.121 ± 0.004 |
| mono | anthropic/claude-sonnet-5.5 | write-only | 5 | 0% [0, 43] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 17.9 ± 6.3 | 3.58x | 40 ± 2 | 0.131 ± 0.018 |
| mono | anthropic/claude-sonnet-5.5 | strict | 5 | 100% [57, 100] | 100% [90, 100] | 86% [71, 94] | 1.17 ± 0.08 | 26.7 ± 5.9 | 2.40x | 45 ± 4 | 0.154 ± 0.019 |
| mono | anthropic/claude-sonnet-5.5 | resume | 5 | 100% [57, 100] | 100% [90, 100] | 86% [71, 94] | 1.14 ± 0.00 | 24.9 ± 2.2 | 2.58x | 44 ± 2 | 0.161 ± 0.015 |
| mono | deepseek/deepseek-v4.1-flash | serial | 5 | 100% [57, 100] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 66.9 ± 6.8 | - | 52 ± 4 | 0.007 ± 0.001 |
| mono | deepseek/deepseek-v4.1-flash | write-only | 5 | 0% [0, 43] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 18.4 ± 2.7 | 3.62x | 51 ± 3 | 0.006 ± 0.001 |
| mono | deepseek/deepseek-v4.1-flash | strict | 5 | 100% [57, 100] | 100% [90, 100] | 77% [61, 88] | 1.34 ± 0.16 | 41.2 ± 8.6 | 1.62x | 69 ± 9 | 0.010 ± 0.002 |
| mono | deepseek/deepseek-v4.1-flash | resume | 5 | 100% [57, 100] | 100% [90, 100] | 83% [67, 92] | 1.20 ± 0.16 | 29.2 ± 8.1 | 2.29x | 58 ± 8 | 0.009 ± 0.003 |
| mono | openai/gpt-5.6-terra | serial | 5 | 100% [57, 100] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 62.7 ± 4.2 | - | 45 ± 7 | 0.091 ± 0.006 |
| mono | openai/gpt-5.6-terra | write-only | 5 | 0% [0, 43] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 12.3 ± 2.5 | 5.08x | 45 ± 5 | 0.087 ± 0.006 |
| mono | openai/gpt-5.6-terra | strict | 5 | 100% [57, 100] | 100% [90, 100] | 86% [71, 94] | 1.20 ± 0.10 | 25.3 ± 4.5 | 2.47x | 53 ± 4 | 0.109 ± 0.013 |
| mono | openai/gpt-5.6-terra | resume | 5 | 100% [57, 100] | 100% [90, 100] | 83% [67, 92] | 1.23 ± 0.10 | 24.9 ± 0.7 | 2.51x | 57 ± 7 | 0.110 ± 0.008 |
| mono | qwen/qwen4-35b-a3b | serial | 5 | 100% [57, 100] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 61.2 ± 9.7 | - | 46 ± 3 | 0.003 ± 0.000 |
| mono | qwen/qwen4-35b-a3b | write-only | 5 | 0% [0, 43] | 100% [90, 100] | 100% [90, 100] | 1.00 ± 0.00 | 13.4 ± 7.2 | 4.56x | 44 ± 4 | 0.003 ± 0.001 |
| mono | qwen/qwen4-35b-a3b | strict | 5 | 100% [57, 100] | 100% [90, 100] | 83% [67, 92] | 1.31 ± 0.08 | 30.3 ± 3.0 | 2.02x | 62 ± 3 | 0.004 ± 0.001 |
| mono | qwen/qwen4-35b-a3b | resume | 5 | 100% [57, 100] | 100% [90, 100] | 86% [71, 94] | 1.20 ± 0.10 | 21.1 ± 3.9 | 2.90x | 51 ± 6 | 0.003 ± 0.000 |
| shop | anthropic/claude-sonnet-5.5 | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 45.2 ± 2.9 | - | 28 ± 1 | 0.081 ± 0.007 |
| shop | anthropic/claude-sonnet-5.5 | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 13.9 ± 3.3 | 3.25x | 28 ± 2 | 0.080 ± 0.007 |
| shop | anthropic/claude-sonnet-5.5 | strict | 5 | 60% [23, 88] | 92% [75, 98] | 20% [9, 39] | 2.68 ± 0.14 | 44.1 ± 1.7 | 1.02x | 64 ± 3 | 0.227 ± 0.012 |
| shop | anthropic/claude-sonnet-5.5 | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 30.7 ± 1.5 | 1.47x | 44 ± 1 | 0.145 ± 0.007 |
| shop | deepseek/deepseek-v4.1-flash | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 52.7 ± 7.6 | - | 43 ± 5 | 0.006 ± 0.001 |
| shop | deepseek/deepseek-v4.1-flash | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 12.5 ± 1.4 | 4.22x | 40 ± 3 | 0.005 ± 0.001 |
| shop | deepseek/deepseek-v4.1-flash | strict | 5 | 20% [4, 62] | 84% [65, 94] | 20% [9, 39] | 2.68 ± 0.14 | 47.3 ± 8.3 | 1.11x | 102 ± 2 | 0.014 ± 0.001 |
| shop | deepseek/deepseek-v4.1-flash | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 36.4 ± 3.8 | 1.45x | 60 ± 4 | 0.008 ± 0.001 |
| shop | openai/gpt-5.6-terra | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 42.1 ± 2.2 | - | 30 ± 1 | 0.057 ± 0.003 |
| shop | openai/gpt-5.6-terra | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 12.5 ± 2.2 | 3.36x | 30 ± 2 | 0.054 ± 0.004 |
| shop | openai/gpt-5.6-terra | strict | 5 | 20% [4, 62] | 84% [65, 94] | 20% [9, 39] | 2.80 ± 0.00 | 45.9 ± 10.1 | 0.92x | 75 ± 1 | 0.177 ± 0.016 |
| shop | openai/gpt-5.6-terra | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 32.6 ± 3.4 | 1.29x | 46 ± 1 | 0.084 ± 0.004 |
| shop | qwen/qwen4-35b-a3b | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 43.2 ± 6.6 | - | 37 ± 8 | 0.002 ± 0.001 |
| shop | qwen/qwen4-35b-a3b | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 13.7 ± 7.1 | 3.14x | 35 ± 7 | 0.002 ± 0.001 |
| shop | qwen/qwen4-35b-a3b | strict | 5 | 40% [12, 77] | 88% [70, 96] | 20% [9, 39] | 2.64 ± 0.21 | 37.0 ± 6.7 | 1.17x | 80 ± 5 | 0.005 ± 0.001 |
| shop | qwen/qwen4-35b-a3b | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 29.3 ± 3.7 | 1.47x | 52 ± 3 | 0.003 ± 0.000 |
| shop | z-ai/glm-5.3 | serial | 5 | 100% [57, 100] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 79.2 ± 27.8 | - | 51 ± 9 | 0.022 ± 0.006 |
| shop | z-ai/glm-5.3 | write-only | 5 | 0% [0, 43] | 100% [87, 100] | 100% [87, 100] | 1.00 ± 0.00 | 28.7 ± 15.6 | 2.76x | 53 ± 7 | 0.029 ± 0.010 |
| shop | z-ai/glm-5.3 | strict | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 2.60 ± 0.18 | 101.6 ± 25.7 | 0.78x | 124 ± 11 | 0.071 ± 0.019 |
| shop | z-ai/glm-5.3 | resume | 5 | 100% [57, 100] | 100% [87, 100] | 20% [9, 39] | 1.80 ± 0.00 | 71.9 ± 34.2 | 1.10x | 76 ± 7 | 0.055 ± 0.019 |

Proportions show a 95% Wilson interval; means show a 95% t-interval half-width.

Failed acceptance checks (count of trials):
- mono / anthropic/claude-sonnet-5.5 / write-only: index x5
- mono / deepseek/deepseek-v4.1-flash / write-only: index x5
- mono / openai/gpt-5.6-terra / write-only: index x5
- mono / qwen/qwen4-35b-a3b / write-only: index x5
- shop / anthropic/claude-sonnet-5.5 / write-only: api-docs x5
- shop / anthropic/claude-sonnet-5.5 / strict: api-docs x1, discount x1
- shop / deepseek/deepseek-v4.1-flash / write-only: api-docs x5
- shop / deepseek/deepseek-v4.1-flash / strict: api-docs x1, discount x2, tax x1
- shop / openai/gpt-5.6-terra / write-only: api-docs x5
- shop / openai/gpt-5.6-terra / strict: api-docs x2, discount x2
- shop / qwen/qwen4-35b-a3b / write-only: api-docs x5
- shop / qwen/qwen4-35b-a3b / strict: api-docs x2, restock x1
- shop / z-ai/glm-5.3 / write-only: api-docs x5
