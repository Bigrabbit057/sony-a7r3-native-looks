# 离线比较工具

`evaluate_samples.py` 比较目标模型、R3 预测、R3 实拍的取样 RGB。它不连接相机，也不生成新配方。只需 Python 标准库。

输入 CSV 示例（以下是示意数字，不是实测结论）：

```csv
label,group,target_r,target_g,target_b,pred_r,pred_g,pred_b,observed_r,observed_g,observed_b
orange,warm,180,100,40,178,102,43,177,103,44
gray,neutral,128,128,128,128,127,128,129,128,128
```

```text
python tools/evaluate_samples.py samples.csv comparison.json
```

省略三个 `observed_*` 列时只做模型间比较。输出总计、分组、逐样本的 MAE、RMSE、95% 绝对误差和最大误差。它们的单位都是 0–255 编码 RGB 值；不是曝光档数、百分比或 ΔE。

边界通道会计数而不自动剔除，避免为了好看的总误差掩盖饱和色问题。每个样本权重相同；需要按暖色/中性等加权优化时，请单独实现目标函数，不能把这里的汇总当成训练损失。

取样前必须完成图像对齐和曝光/白平衡核对；此工具不能判断输入色块是否匹配，也不会把 RAW 默认渲染假定成标准 JPEG。
