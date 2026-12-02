# 模型接入

本技能不绑定模型服务。Codex 或 Claude Code 能正常对话、能在本机运行 Python，就可以使用。

## 已有官方订阅或自己的 API Key

按 Codex 或 Claude Code 的官方文档配置即可，不需要额外步骤。

## 通过 TokenRand 接入

[TokenRand](https://tokenrand.top/) 是本项目维护者运营的按量计费 API 服务。

1. 在官网注册并创建 API Key。
2. 在 Windows 上安装 [TokenRand 桌面端](https://tokenrand.top/download)，填入 Key，用它配置 Codex 或 Claude Code。配置可以回滚。
3. 计费方式和价格说明见[价格与计费说明](https://tokenrand.top/pricing)，线路状态见[渠道状态](https://tokenrand.top/monitor)。你的 Key 当前能用哪些模型，以 `https://tokenrand.top/v1/models` 返回的列表为准。

其他系统或手动配置时，OpenAI 兼容接口的 Base URL 是 `https://tokenrand.top/v1`，具体写法以官网教程为准。

每次请求的输入、输出、缓存和扣费记录可在官网的用量页查看。
