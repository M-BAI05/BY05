# BY05 — 全功能硬件与 LoRa 远程监测调试上位机

基于 `PyQt6` 与 `pyqtgraph` 构建的跨协议嵌入式与物联网硬件调试上位机，支持串口、TCP、UDP、MQTT 与内置 LoRa 多节点仿真，免配置即可开箱使用。

---

## 开箱即用（免配置环境）

1. 前往 [Releases v1.0](https://github.com/M-BAI05/BY05/releases/tag/v1.0) 下载 `BY05-v1.0-win64.zip`。
2. 解压到任意英文或中文目录。
3. 双击目录内的 **`BY05.exe`** 即可直接启动（内置完整 Python 运行时与全部依赖，无需安装 Python 或任何第三方库；配置文件自动保存在程序同级 `config/settings.json`）。

> 若连接实体 USB 转串口板（CH340 / CP2102 / FT232 等），系统需具备对应 USB-UART 硬件驱动方能识别 COM 口。

---

## 核心特性

- **6 种通信后端**：
  - **串口 (UART/TTL/RS485)**：波特率/数据位/校验/停止位/流控、`DTR`/`RTS` 控制、`Break` 脉冲、`CTS`/`DSR`/`RI`/`CD` 电平指示
  - **TCP 客户端 / TCP 服务端**：断线自动重连、服务端多客户端接入、单播/广播发送与踢出客户端
  - **UDP 端点**：独立监听与目标发送
  - **MQTT 代理**：鉴权、动态主题订阅/发布、QoS 0/1/2
  - **内置仿真设备**：`LoRa 多节点网关`（JSON 遥测 + AT 指令 + Modbus RTU 应答）、`4 通道波形`（JSON/CSV/JustFloat）、`纯数据回环`
- **收发终端**：`ASCII` / `HEX` / `HexDump` 视图切换、编码选择（UTF-8/GBK/ASCII）、毫秒时间戳、正则/关键字过滤、转义符发送、行尾与 9 种尾部校验自动附加、定时循环发送、分片文件发送进度条及 `.txt`/`.csv`/`.bin` 导出。
- **多协议实时示波器**：支持 `Auto`、`CSV/FireWater`、`Key=Value`、`JSON`、`JustFloat 二进制`、`自定义正则` 6 种解析器，十字准星读数、通道统计（当前值/最小/最大/均值/采样率 Hz）及 CSV 导出。
- **指令集与自动化**：分组快捷指令管理、多步序列执行器（循环次数 + 期望应答校验与超时告警）、智能自动应答引擎（Contains/Regex/HEX 匹配 + 延时应答）。
- **LoRa 与 Modbus 协议面板**：多节点在线/离线状态监测、RSSI/SNR 汇总、下行指令下发、云端 MQTT 转发桥；Modbus RTU 主站（`0x01`/`0x02`/`0x03`/`0x04`/`0x05`/`0x06`/`0x10`）报文预览、定时轮询及多格式寄存器解码。
- **4 合 1 工程工具箱**：11 种校验码计算器、进制与 IEEE-754 大小端双向转换、32 位交互式寄存器位域与位段提取、LoRa 空口耗时 (ToA) 计算器。
- **昼夜护眼主题、精确缩放与多语言**：
  - 4 套即时主题：日间晴空、夜间深邃、护眼暖纸、护眼深绿
  - 80%–150% 精确缩放，流式折行自适应布局（`FlowLayout` + `AdaptiveStackedWidget`）防止溢出屏幕边界
  - 简体中文 / English / 繁體中文 无重启热切换

---

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| `F5` | 连接 / 断开 |
| `Ctrl+Enter` | 发送终端输入内容 |
| `Ctrl+L` | 清空终端日志 |
| `Ctrl++` / `Ctrl+=` | 放大界面 (+10%) |
| `Ctrl+-` | 缩小界面 (-10%) |
| `Ctrl+0` | 恢复 100% 缩放 |
| `Ctrl+1` ~ `Ctrl+6` | 切换 6 个主功能页 |

---

## 源码运行与手动打包

```powershell
pip install -r requirements.txt
python main.py
```

使用 PyInstaller 生成免环境分发目录：

```powershell
pip install pyinstaller
$env:QT_API = "PyQt6"
pyinstaller --noconfirm --clean --windowed --onedir --name BY05 --exclude-module PyQt5 --exclude-module matplotlib --exclude-module tkinter --hidden-import PyQt6.uic --hidden-import PyQt6.QtSvg --hidden-import PyQt6.QtOpenGL --hidden-import PyQt6.QtOpenGLWidgets --hidden-import PyQt6.QtPrintSupport --collect-submodules pyqtgraph --collect-submodules serial --collect-submodules paho main.py
```

---

## 开源协议

基于 [MIT License](LICENSE) 开源。
