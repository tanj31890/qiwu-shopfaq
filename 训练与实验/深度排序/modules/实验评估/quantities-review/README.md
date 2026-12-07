# 数量复核

数量复核用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `fresh-run/` | 独立运行。包含 1 个 JSON 文件。 |
| `check_si.py` | Two-stage controls constructed from synthetic labelling-jig documents. |
| `fresh-code.json` | 独立代码记录。可查看 `files`、`protocol`。 |
| `fresh_grade.py` | Grade immutable all-buttons predictions. No model or route import. |
| `fresh_protocol.py` | Bind a new independent panel only after freezing the repaired choice interface and grader. |
| `grade_menu.py` | Grade immutable all-buttons predictions. No model or route import. |
| `grade_minus.py` | Second-panel input-format erratum for the Unicode mathematical minus (U+2212). |
| `grade_si.py` | Scorer input-format erratum: allow one SI separator between a magnitude and a unit. |
| `menu_workflow.py` | Publish the existing verified-choice workflow with automatic suggestions disabled. |
| `panel.py` | Freeze code, or predict all displayed buyer clicks with labels inaccessible. |
| `si_workflow.py` | Evaluate SI-spaced catalogue quantities while quoting the selected original verbatim. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
