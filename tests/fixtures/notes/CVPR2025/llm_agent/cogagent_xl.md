# CogAgent-XL: Scaling Visual Language Models for Web Navigation

**会议**: CVPR2025
**arxiv**: [2503.05003](https://arxiv.org/abs/2503.05003)
**代码**: [link](https://github.com/example/cogagent-xl)
**领域**: GUI agent, multimodal, web agent
**关键词**: gui agent, web agent, vision-language, multimodal, navigation, ui understanding

## 一句话总结

A 30 B-parameter visual language model finetuned for multi-step web navigation, beating GPT-4V on Mind2Web by a wide margin.

## 背景与动机

Most GUI agent work focuses on single-click prediction; real workflows need multi-step navigation with memory.

## 方法详解

We pretrain on 80 M web screenshots paired with DOM, then RLHF with click-success reward.

## 实验关键数据

Mind2Web step success 62 %, +18 over GPT-4V.

## 局限与展望

Compute-heavy; not yet runnable on consumer hardware.

## 相关论文

- anchor-gui
- SeeClick
