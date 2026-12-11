# 实测抓包：让 Pi 生成一张高清科研曲线图（9 步跨层全链路）

- **任务提示词**：`读取 demo/data/sensor_decay.csv，写 Python 脚本绘制带指数包络线与极值标注的阻尼衰减曲线图并导出 PNG。`
- **真实数据文件**：`demo/data/sensor_decay.csv`（21 行采样）
- **Agent 编写的脚本**：`demo/plot_curve.py`
- **实际运行 stdout**：`PLOT_OK: rows=21, rmse=0.0098V, output=damped_curve_output.svg`
- **最终产物**：`demo/damped_curve_output.svg` / `demo/damped_curve_output.png`
