# Dữ liệu benchmark cho TASK-76 / index (RAG)

`raw/` và `prepared/` **không commit** (lớn, tải lại được). Chỉ commit `task81_qasper.jsonl` (bộ câu hỏi chung
cho TASK-81, Qasper giấy phép CC BY 4.0). Tải đúng các file dưới đây rồi chạy:

```bash
experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_data.py qasper conditionalqa nq mlqa
```

Kiểm mã SHA-256 trước khi dùng: khác mã = khác dữ liệu so với lần chạy đã báo cáo.

| Bộ | Nguồn chính thức | File → `raw/<bộ>/` | SHA-256 | Giấy phép |
|---|---|---|---|---|
| Qasper (NAACL 2021) | `https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz` | giải nén ra `qasper-test-v0.3.json` | `6e29ad41…aa884e5` (json), `72a52a41…02fb7c7` (tgz) | CC BY 4.0 |
| Qasper train-dev, chỉ cho tập test cuối (`prepare_final.py`, 19/12) | `https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz` | giải nén `qasper-dev-v0.3.json`, `qasper-train-v0.3.json` vào `raw/qasper-dev/` | `a28fdf96…1bdb5a` (tgz), `2ae7ee62…1af93` (dev json), `9458bfe7…bc88bf4` (train json) | CC BY 4.0 |
| ConditionalQA (ACL 2022) | `https://raw.githubusercontent.com/haitian-sun/ConditionalQA/master/v1_0/{dev,documents,train}.json` (`train.json` chỉ cho tập test K1, tải 26/12, `2976f448…bc2d`) | `dev.json`, `documents.json`, `train.json` | `a06cfe3e…71bb`… xem `prepared/conditionalqa/report.json` | theo repo tác giả |
| Natural Questions (TACL 2019) | Hugging Face `google-research-datasets/natural_questions`, `default/validation-0000{0..6}-of-00007.parquet` (kho `storage.googleapis.com` cũ trả 403) | 7 file parquet | xem `prepared/nq/report.json` | CC BY-SA 3.0 |
| BEIR-FiQA (NeurIPS 2021 D&B) | `https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/fiqa.zip` | giải nén ra `fiqa/` | `32c7df99…ad02` (zip) | theo BEIR |
| MLQA, tiếng Việt (ACL 2020) — thay UIT-ViQuAD từ 02/12 | `https://dl.fbaipublicfiles.com/MLQA/MLQA_V1.zip` | giải nén `MLQA_V1/test/test-context-vi-question-vi.json` vào `raw/mlqa/` | `4783e233…c098` (json), `246e8089…2baac8` (zip) | CC BY-SA 3.0 |
| HotpotQA (EMNLP 2018), TASK-82 | Hugging Face `hotpotqa/hotpot_qa`, cấu hình `distractor`, tập `validation` (`https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/main/distractor/validation-00000-of-00001.parquet`; máy chủ chính thức curtis.ml.cmu.edu không phân giải được 05/12) | `raw/hotpot/hotpot_dev_distractor.parquet` | `c20b638c…f7c6` | CC BY-SA 4.0 |
| ~~UIT-ViQuAD 1.0 (COLING 2020)~~ | Không dùng: phải ký thỏa thuận với tác giả; bản 2.0 tìm được không xác minh được nguồn (log-khoa.md, đăng ký bổ sung 02/12) | — | — | — |

Mã băm đầy đủ của mọi file nằm trong `prepared/<bộ>/report.json` (trường `source_sha256`) sau khi chạy
`prepare_data.py`, và được chép vào `docs/tasks/2026-11-16/log-khoa.md`.
