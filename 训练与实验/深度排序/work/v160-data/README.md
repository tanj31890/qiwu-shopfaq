# ABCD v1.1 auxiliary customer-workflow data

ABCD contains human-to-human roleplay for a fictional retailer. The dialogue language is English. Use these examples to study customer intent and workflow-related language. All action annotations describe observed fictional workflow events. [Official repository](https://github.com/asappresearch/abcd) · [Dataset paper](https://aclanthology.org/2021.naacl-main.239/) · [Pinned MIT license](https://github.com/asappresearch/abcd/blob/6b8700ce67c6b37b062dd7a60abc76d7ef832a97/LICENSE).

| Official partition | Source dialogues | Exported dialogues | Retained customer turns | Action prefixes |
|---|---:|---:|---:|---:|
| Train | 8,034 | 7,959 | 43,562 | 8,226 |
| Dev | 1,004 | 995 | 5,648 | 1,081 |

- `{train,dev}.dialogue.jsonl` stores one row per retained conversation. Fields are `dialogue_id`, `flow`, `intent`, and ordered `customer_turns`. The gold intent is conversation-level. Early turns can be ambiguous and later turns can express other concerns.
- `{train,dev}.action.jsonl` adds `action`, `cutoff_source_turn`, and `action_source_turn`. Both indices are one-based positions in the original role sequence. The label is the first annotated action after the latest retained customer turn and before any new customer turn. Intervening agent turns can affect the action. Rows with no action in that interval are absent, so scores on this subset concern action identification conditional on an observed action. Use labels only for offline analysis.
- The builder maps 1,926 numbered storewide and product variants to official parent labels. It excludes 29 dialogues across two source labels absent from the ontology. Across exported dialogues, 54 official intent labels are observed.
- Privacy filtering uses upstream delexicalization plus whole-turn removal for contact prompts and replies, name introductions, known scenario identifiers and action argument literals for potentially sensitive actions, unresolved placeholders, digits, email markers, and common URL patterns. Dropping entire turns also removes some valid language. This heuristic can miss unannotated free-text disclosures. No agent text, original transcripts, scenario values, action arguments, or response retrieval candidates are exported. A source-alignment audit checked every retained customer turn and every labeled action position.
- Official dialogue ID sets are disjoint. Exact text repeats across partitions include 10 unique full sequences, 88 unique openings, and 27 dev action rows whose exact prefixes occur in train action rows. For overlap-free auxiliary measurements, filter dev with the exact input representation used to fit the model. If fitting on all train prefixes, compare each evaluation input with all train prefixes. Keep source dialogue IDs grouped for any additional split.
- ABCD labels and actions stay separate from ShopFAQ product evidence, policy, and ranking data. The official archive contains a test partition. The builder emits train and dev only.

## Rebuild

Run with Python 3.7 or newer and the standard library.

```powershell
git clone https://github.com/asappresearch/abcd abcd-src
git -C abcd-src checkout 6b8700ce67c6b37b062dd7a60abc76d7ef832a97
python build_abcd.py abcd-src rebuilt
```

The builder checks SHA-256 for the official compressed dataset, ontology, and MIT license. The manifest includes output hashes, label counts, exclusion counts, provenance, and exact cross-split overlap. A clean rebuild produced byte-identical copies of all six generated files, including the manifest and license.
