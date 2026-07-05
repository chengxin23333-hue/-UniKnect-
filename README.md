# 基于 UniKnect 的智慧农业监测与预警系统

本项目是基于 UniKnect 开发板和移远云平台设计的智慧农业监测与预警系统。系统支持温湿度、光照、土壤湿度、空气质量等环境数据采集，并通过本地显示、云端上传、短信/语音报警和执行器联动实现农业环境监测与异常预警。

## 功能特点

- 采集温湿度、光照、土壤湿度、CO2、TVOC、倾斜和震动等环境数据
- 支持 LCD 本地数据显示和多页面交互
- 接入移远云平台，实现数据上传和远程控制
- 支持短信报警和语音电话报警
- 支持水泵、风扇、补光灯等执行器联动控制
- 支持阈值配置、报警等级判断和云端物模型上报

## 项目结构

```text
.
├─ src/                 # 设备端 MicroPython 核心代码
├─ docs/                # 项目报告和使用说明
├─ cloud/               # 移远云物模型文件
├─ hardware/            # 硬件原理图和连接资料
├─ assets/              # 项目实物图、App 和云平台截图
├─ LICENSE              # 开源许可证
└─ README.md            # 项目说明
```

## 主要代码

```text
src/
├─ main.py              # 主程序入口
├─ config.py            # 引脚、阈值、功能开关和云平台配置
├─ sensors.py           # 传感器数据采集
├─ display.py           # LCD 显示界面
├─ cloud.py             # 移远云连接和物模型通信
├─ alarm.py             # 报警等级判断
├─ actuators.py         # 水泵、风扇、补光灯等执行器控制
├─ alert_sms.py         # 短信报警
├─ alert_voice.py       # 语音电话报警
├─ buttons.py           # 五向按键处理
├─ audio.py             # 本地音频/TTS 播放
├─ ui.py                # 本地菜单和交互状态
└─ chinese_font.py      # 中文点阵字库
```

## 使用说明

详细使用步骤见：

```text
docs/user-guide/使用说明.md
```

项目报告见：

```text
docs/report/基于UniKnect的智慧农业监测与预警系统.pdf
```

## 云平台物模型

移远云物模型文件位于：

```text
cloud/quectel_agri_full_tsl_p11yNf.json
```

使用时需要在移远云平台中创建产品和设备，并确保代码中的物模型 ID 与云平台配置一致。

## 安全说明

公开仓库中的配置文件已将手机号、产品密钥等敏感信息替换为占位符。实际部署时，请在本地修改 `src/config.py`，不要将真实手机号、产品密钥、设备密钥等信息提交到 GitHub。

## 开源协议

本项目采用 MIT License 开源。
