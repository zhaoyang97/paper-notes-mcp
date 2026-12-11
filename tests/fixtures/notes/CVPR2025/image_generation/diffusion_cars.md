# Diffusion Cars: Photorealistic Driving Scene Generation

**会议**: CVPR2025
**arxiv**: [2504.30001](https://arxiv.org/abs/2504.30001)
**代码**: [link](https://github.com/example/diffcars)
**领域**: image generation, autonomous driving
**关键词**: diffusion, generation, autonomous driving, scene synthesis

## 一句话总结

A latent diffusion model conditioned on BEV layouts that generates photorealistic multi-camera driving scenes.

## 背景与动机

Real-world driving data is expensive; high-fidelity simulation could close the gap.

## 方法详解

Stable Diffusion XL backbone + a BEV-to-camera projection adapter; 6-view consistency loss.

## 实验关键数据

FID 18.4 on nuScenes synthetic split.

## 局限与展望

Cross-weather generalisation untested; lighting consistency across views still imperfect.

## 相关论文

- BEVFormer
- DriveGAN
