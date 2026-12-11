# Tree-of-Thought Verification for Mathematical Olympiad Problems

**会议**: NeurIPS2025
**arxiv**: [2506.07005](https://arxiv.org/abs/2506.07005)
**代码**: [link](https://github.com/example/tot-math)
**领域**: LLM reasoning, tree of thought
**关键词**: tree of thought, reasoning, verification, math, llm, search

## 一句话总结

A best-first tree-of-thought search with a learned step-verifier solves a quarter of IMO-style problems with a 70 B LLM.

## 背景与动机

Linear CoT cannot recover from a bad first step; search + verification can.

## 方法详解

Beam search over partial proofs; PRM-style step verifier trained on synthetic counter-examples.

## 实验关键数据

PutnamBench 24 % solved (+15 over plain CoT).

## 局限与展望

Compute per problem is high (~500 nodes).

## 相关论文

- Tree of Thoughts
- Process reward models
