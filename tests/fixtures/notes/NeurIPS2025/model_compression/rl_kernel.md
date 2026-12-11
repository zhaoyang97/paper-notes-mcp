# GPU Kernel Autotuning via Reinforcement Learning

**会议**: NeurIPS2025
**arxiv**: [2507.11006](https://arxiv.org/abs/2507.11006)
**代码**: [link](https://github.com/example/rl-kernel)
**领域**: model compression, systems
**关键词**: gpu, kernel, autotuning, reinforcement learning, performance, compilation

## 一句话总结

An RL agent autotunes CUDA kernel parameters, matching expert hand-tuned baselines on transformer attention kernels with 5x less search budget.

## 背景与动机

Manual kernel tuning does not scale to the long-tail of hardware × workload combinations.

## 方法详解

PPO over a search space of tile size, vectorisation, register pressure; reward = measured throughput.

## 实验关键数据

FlashAttention-2 reproduction within 2 % of hand-tuned throughput.

## 局限与展望

Each new GPU generation requires retraining; safety bounds on resource use not yet enforced.

## 相关论文

- AutoTVM
- Ansor
