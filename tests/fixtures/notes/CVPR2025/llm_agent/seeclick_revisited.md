# SeeClick Revisited: A Stronger GUI Grounding Baseline

**会议**: CVPR2025
**arxiv**: [2502.21002](https://arxiv.org/abs/2502.21002)
**代码**: [link](https://github.com/example/seeclick-r)
**领域**: GUI agent, vision-language model, ui grounding
**关键词**: gui agent, click prediction, vision-language, ui understanding, screenshot, grounding

## 一句话总结

Rebuilds the SeeClick baseline with curriculum data filtering and a denser screenshot encoder, narrowing the gap to anchor-gui on cross-platform click accuracy.

## 背景与动机

Recent reports claim large gains over SeeClick, but the baseline was undertuned. We rerun with a fair budget.

## 方法详解

Curriculum from low-res icon classification to full-screen instruction following; ViT-H/14 encoder; same loss family as anchor_gui.

## 实验关键数据

ScreenSpot 76.1 click accuracy, +4 over the original SeeClick paper.

## 局限与展望

Still slower than anchor_gui at inference.

## 相关论文

- anchor-gui
- CogAgent
