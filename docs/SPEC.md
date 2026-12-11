# 操作与数据字段

所有操作接受 JSON 对象。`open` 接收 `case`、`station`、`title` 和 1 至 12 个 `zones`，每个区声明 `key`、`shelf` 和目标样本数 `target`。同一案例的注册配置一经建立不可改动。样本总数上限 320。`cases`、`station-coverage`、`progress` 查看收集进度。

`intake` 接收 `case`、`batch`、`scanner`、`pairs`。每个配对声明同标签读数 `key`、`zone`、采集 `trigger`、应读字数 `expected` 和两块板的 `control_missing`、`trial_missing`。缺字数不可超过应读字数。分片可按等价内容重传，同一个配对不能从另一个上传重入。封样 `seal` 需要每个区达到其目标。`samples` 查询原始配对，`paired-export` 导出指定区的封样配对记录。

遇到设备日志允许谱系更正时，用 `correct` 提交 `case`、`notice`、`zone`、`sources`（当前活动触发组数组）、`merged`（新触发键）和 `note`。更正只合并同区已经封样的活动触发组。`origins`、`notices`、`source-change` 可查谱系和受影响样本。封样的原读数和同标签配对身份保持可查。

`diagnose` 按 `case` 读取两块板的配对量、观察差、实际来源分组与主管审核。可附 `zone` 和历史谱系 `edition`。`compare` 用 `case`、`zone`、`from`、`to` 对照两次谱系下的报告。`review` 使用 `case`、`zone`、`audit`、`supervisor`、`state` 和 `note` 写入纸面审批，`state` 可为 `approved` 或 `held`。

`prepare` 接收 `case`、`order`、`reader` 和 `policy`（`bound` 整卡或 `separate` 分区），可选 `zones`。`draft`、`sizes`、`fit-reader` 可查看文件体积和签验件数。`take-cover` 传原 `case`、`order`、`reader` 获取封面和回执。持回执调用 `take-annexes`，入参同上并附 `receipt`。`resume-order` 可恢复原订单和收件回执。`copy-annex` 只拷贝已登记收件的文件。

`verify` 以 `case`、`order`、`proof`、`receipt` 验证归档册上的文件。`verify-download` 可进一步校验下载字节数和 JSON 内容。`audit`、`inspect-order` 查看正文登记记录及其对应证据版。这里的签验使用内容摘要与归档收件证明。
