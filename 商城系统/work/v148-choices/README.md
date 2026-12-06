# v148 厂商原件互动入口

从独立入口默认开启 v147 的签名商品字段菜单和同会话双问续签。入口向现有核验流程传递空建议函数，运行时无需模型目录。原有规则仍可提供有原件依据的首答，买家明确选择后仍按既有入口回读原件。

启动时使用与 v144 课程应用相同的工作目录、已装目录配置和数据库参数，仅替换宿主为本目录的 host.py。参数 --choices-receipt 可选，写入本地候选提议轨迹，目录须已存在。保留 work/v141-training/local-deps 作为本地运行依赖路径。冻结宿主和评分器均原样复用。

已用 v147 原评分器执行两路 HTTP。6/6 互动任务、8/8 出处与数值、3/3 完整互动对，两路均无错引和越权披露。该面板的自动公开首答仍各 0/7。结果见 locked-replay/http/summary.json。

从工作区根目录复现，结果目录必须是新目录。

python -B -X utf8 work/v147-choice/evaluate_choice.py --host work/v148-choices/host.py --label v148-menu-only --out work/v148-choices/recheck

额外运行原规则与签名检查，两个入口分别对四组完整颜色和称重口径正确出证，对四组不完整、矛盾或实测口径保持未答。双问成功续签，拒绝过期转录、跨入口和改写历史的句柄。见 rule-controls/results.json。
