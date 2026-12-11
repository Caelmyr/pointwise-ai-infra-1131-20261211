# 操作与数据字段

所有操作接受 JSON 对象。`open` 接收 `case`、`station`、`title` 和 1 至 12 个 `zones`，每个区声明 `key`、`shelf` 和目标样本数 `target`。同一案例的注册配置一经建立不可改动。样本总数上限 320。`cases`、`station-coverage`、`progress` 查看收集进度。

`intake` 接收 `case`、`batch`、`scanner`、`pairs`。每个配对声明同标签读数 `key`、`zone`、采集 `trigger`、应读字数 `expected` 和两块板的 `control_missing`、`trial_missing`。缺字数不可超过应读字数。分片可按等价内容重传，同一个配对不能从另一个上传重入。封样 `seal` 需要每个区达到其目标。`samples` 查询原始配对，`paired-export` 导出指定区的封样配对记录。

遇到设备日志允许谱系更正时，用 `correct` 提交 `case`、`notice`、`zone`、`sources`（当前活动触发组数组）、`merged`（新触发键）和 `note`。更正只合并同区已经封样的活动触发组。`origins`、`notices`、`source-change` 可查谱系和受影响样本。封样的原读数和同标签配对身份保持可查。

`diagnose` 按 `case` 读取两块板的配对量、观察差、实际来源分组与主管审核。可附 `zone` 和历史谱系 `edition`。`compare` 用 `case`、`zone`、`from`、`to` 对照两次谱系下的报告。`review` 使用 `case`、`zone`、`audit`、`supervisor`、`state` 和 `note` 写入纸面审批，`state` 可为 `approved` 或 `held`。

`robustness`（别名 `exclusion`）是采集来源排除诊断，接收 `case`，可选 `zone`、`edition`（默认当前谱系版）。每区返回当前谱系版 `edition`/`latest`、谱系摘要 `lineage`、原始配对块 `original`（含 `observed_delta` 原始配对总差，以及以全部应读总字数为分母的 `rate_diff`）、对每个**活动采集来源整组排除**后的 `exclusions` 见证（来源键、成员配对、剩余对数与应读总字数、两板缺字合计、精确 `rate_diff` 分数线框与复核公式）、精确区间 `interval`，以及带各自排除见证的 `bounds.lower`/`bounds.upper`。判定 `verdict` 为 `certified` 时给出稳定方向：所有排除情形下 `r_control - r_trial >= 1/8` 记 `direction=trial`（候选板至少少缺 1/8），全部 `<= -1/8` 记 `direction=control`；活动来源少于 2 个返回 `insufficient-sources`，区间穿过门槛返回 `threshold-crossed`，正负方向互现返回 `direction-unstable`，边际不足返回 `margin-below-threshold`，后四类均为 `certified=false`、`status=insufficient-evidence`。分数以 `{numerator, denominator}` 精确表示，等号按通过处理；分母随排除集合变化，原始配对无需重新采集。

`prepare` 接收 `case`、`order`、`reader` 和 `policy`（`bound` 整卡或 `separate` 分区），可选 `zones` 与 `gate`。`gate` 可选 `exclusion`（别名 `robustness`、`source-exclusion`）：启用后承诺写入订单头，`take-annexes` 按**领取当时的有效谱系**重算 `robustness`，只放行 `verdict.certified` 的区；`separate` 下未通过的区进入 `waiting_evidence` 与 `gate_holds`，已发附件、原封面与回执不受影响；`bound` 下任一区未通过则整份完整正文暂缓，`pending_zones` 仍列出全部待交范围。不传 `gate` 的订单保持原有主管纸面审批驱动的人工归档。`draft`、`sizes`、`fit-reader` 可查看文件体积、签验件数，以及启用 gate 后的 `gated`、`gated_signature_checks`、`gate_blocked_zones` 预览。`take-cover` 传原 `case`、`order`、`reader` 获取封面和回执。持回执调用 `take-annexes`，入参同上并附 `receipt`，也可对未承诺 gate 的订单单次附 `gate`。`resume-order` 可恢复原订单和收件回执，并返回订单 `gate` 与当前证据下的 `gate_holds`。`copy-annex` 只拷贝已登记收件的文件。

`verify` 以 `case`、`order`、`proof`、`receipt` 验证归档册上的文件。`verify-download` 可进一步校验下载字节数和 JSON 内容。`audit`、`inspect-order` 查看正文登记记录及其对应证据版。这里的签验使用内容摘要与归档收件证明。
