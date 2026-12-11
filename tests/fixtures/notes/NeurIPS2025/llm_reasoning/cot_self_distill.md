# Chain-of-Thought Self-Distillation for Math Reasoning

**会议**: NeurIPS2025
**arxiv**: [2505.18004](https://arxiv.org/abs/2505.18004)
**代码**: [link](https://github.com/example/cot-sd)
**领域**: LLM reasoning, chain-of-thought
**关键词**: chain of thought, reasoning, distillation, math, self-improvement, llm

## 一句话总结

A self-distillation pipeline that lets a 7 B LLM teach itself to produce shorter, more accurate chain-of-thought solutions on math benchmarks.

## 背景与动机

CoT prompting helps small models reason but produces verbose, error-prone traces.

## 方法详解

We sample 20 candidate CoT solutions per problem, score them with a verifier, and finetune on the top-scoring traces. Iterate 3 rounds.

## 实验关键数据

GSM8K accuracy 71.4 (+12 over baseline), MATH 28.9 (+9).

## 局限与展望

Quality of the verifier is the bottleneck.

## 相关论文

- Self-Refine
- STaR
