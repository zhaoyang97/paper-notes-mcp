# Anchor: Vision-Language GUI Agent for Cross-Platform Click Prediction

**会议**: CVPR2025
**arxiv**: [2501.10001](https://arxiv.org/abs/2501.10001)
**代码**: [link](https://github.com/example/anchor-gui)
**领域**: GUI agent, vision-language model, click prediction
**关键词**: gui agent, click prediction, vision-language, ui understanding, screenshot

## 一句话总结

A vision-language model that predicts user click positions on cross-platform GUI screenshots using a unified bounding-box prediction objective.

## 背景与动机

GUI agents need to translate natural-language user goals into precise click coordinates on screenshots that vary wildly across operating systems and applications. Existing approaches train per-platform models, which scale poorly and miss cross-platform transfer.

## 方法详解

We unify GUI screenshot understanding and click prediction into a single vision-language model with a bounding-box regression head. Training data is harvested from public Android, iOS, Windows, and web GUI traces. We finetune CLIP-ViT-L on 1.2 M (screenshot, instruction, click) triplets.

## 实验关键数据

On the ScreenSpot benchmark, anchor-gui hits 78.4 click accuracy, +6.1 over prior SOTA SeeClick.

## 局限与展望

Click-only; does not support drag, scroll, multi-step plans. Long-context screen states untested.

## 相关论文

- SeeClick: GUI grounding via visual perception
- CogAgent: A visual-language model for GUI agents
