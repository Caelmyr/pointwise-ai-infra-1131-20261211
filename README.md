# InkProof 冷库标签盲审台

## 本机运行

在工程根目录用 Python 3.11 启动，依赖仅标准库。

```sh
export PYTHONPATH=src
python3 -m unittest discover -s tests -v
python3 -m inkproof --book desk.book.json demo
python3 -m inkproof bench --pairs 120 --rounds 400
python3 -m inkproof fault-replay --seed 23 --rounds 256
```

`demo` 入库一组标签观测、完成封样，由主管审批，收取封面和正文，并校验收件凭证。分步查看另一组样例可用：

```sh
python3 -m inkproof --book examples.book.json open --file examples/open.json
python3 -m inkproof --book examples.book.json intake --file examples/intake.json
python3 -m inkproof --book examples.book.json seal --json '{"case":"bay-4"}'
python3 -m inkproof --book examples.book.json diagnose --json '{"case":"bay-4"}'
```

### 采集来源排除诊断

`robustness`（HTTP 同路径 `POST /v1/robustness`，别名 `exclusion`）按区把当前谱系里的
**每个有效采集来源整组排除一次**，两个缺字率都以剩余配对的应读总字数为分母，返回当前谱系版、
原始配对总差、精确区间 `[lower, upper]` 以及上下界各自可复核的排除见证；只有所有排除情形下
同一块板都至少少缺 `1/8`（精确分数比较，等号通过）才给出 `verdict.certified=true` 与稳定方向，
来源不足、区间穿门槛或方向不稳时明确返回证据不足及原因。

需要让归档台按该诊断约束续领正文时，在 `prepare` 上可选 `gate:"exclusion"`
（与 `separate` 分区签验搭配：每区一份附件、各自签验；也支持 `bound`，任一区不过则整单暂缓）。
gate 承诺写入订单头；`take-annexes` 按领取当时的有效谱系过滤附件，`resume-order` 返回
`gate_holds`。不传 `gate` 的人工归档链路保持不变。

给定同案（dock 七组 `(12,4,1)…`、aisle 七组 `(12,2,1)…`，初始触发 D0–D6/A0–A6，
更正单确认 A1–A4 同一次采集）的双腿复跑（正常归档 + 收封面后更正 + 重开进程按原回执续领）：

```sh
PYTHONPATH=src python3 scripts/replay_1131.py
```

脚本会跑通 CLI/HTTP/账本链路、断言全部关键分数与签验结果，并把对照表写入
`docs/REPLAY-1131.md`，账本落在 `/tmp/inkproof-gsb-1131/`（可用 `INKPROOF_REPLAY_DIR` 改目录）。
预期结论：dock 区间 `[13/72, 17/72]` 两版均通过，正常发 2 份分区签验件中的 dock 份；
aisle 更正前 `[25/88, 15/43]` 通过，A1–A4 合并后区间变为 `[1/12, 15/43]`、下界见证即合并源，
判定 `threshold-crossed`，续领只发 dock 1 份、aisle 等待，原封面验签仍有效；未启用 gate 的
人工订单仍发齐 2 份。

HTTP 可用 `python3 -m inkproof --book desk.book.json serve` 启动。`GET /healthz` 检查存储可读性，`GET /routes` 列出操作名，`POST /v1/<操作名>` 接收 `application/json`。CLI 与 HTTP 共用同一册归档账本。

## 可选容器运行

```sh
docker compose up --build
```

对外端口 `23161`。归档账本保存在命名数据卷中。
