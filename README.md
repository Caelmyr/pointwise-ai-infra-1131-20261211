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

HTTP 可用 `python3 -m inkproof --book desk.book.json serve` 启动。`GET /healthz` 检查存储可读性，`GET /routes` 列出操作名，`POST /v1/<操作名>` 接收 `application/json`。CLI 与 HTTP 共用同一册归档账本。

## 可选容器运行

```sh
docker compose up --build
```

对外端口 `23161`。归档账本保存在命名数据卷中。
