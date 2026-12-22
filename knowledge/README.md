# 个人知识库

这里记录从实验中归纳出的机制、性能模型、API 使用经验和分析方法。完整的实验过程与结果保留在 [lab](../lab/README.md)，系列文章围绕读者的问题重新组织这些材料。

- [异构程序的构建与执行机制](heterogeneous_execution/README.md) 对照 CPU 调试、SIM 仿真和 NPU 真机的执行路径，梳理异构计算中 Host 与 Device 的分工，并从二进制产物角度核对 Fatbin 封装与装载。
