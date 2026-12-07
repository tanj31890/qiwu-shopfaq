# 商城问答

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存商城问答材料。

## 本目录结构

### 子目录

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-corpus/` | 商品目录语料。包含 6 个 JSON 文件、6 个 PY 文件。 |
| `catalogue-installed/` | 商品目录已收录。包含 3 个 JSON 文件、1 个 JSONL 文件。 |
| `catalogue-models/` | 商品目录模型文件。包含 1 个 JSON 文件。 |
| `catalogue-reviewed/` | 商品目录已复核。包含 2 个 JSON 文件、1 个 JSONL 文件。 |
| `compiled-source/` | 整理后来源。包含 2 个 JSON 文件。 |
| `data/` | 数据。包含 6 个 JSON 文件、1 个 JSONL 文件。 |
| `model-data/` | 模型数据。包含 5 个 JSON 文件、4 个 JSONL 文件。 |
| `supplemental/` | 补充。包含 3 个 JSON 文件、2 个 JSONL 文件。 |
| `web/` | 网页。包含 2 个 HTML 文件、2 个 JS 文件。 |

### 程序

| 文件或目录 | 用途 |
| --- | --- |
| `after_sales.py` | Private, local after-sales requests. Authoritative order prices are in integer cents. |
| `bge_field_shadow.py` | Run a local BGE cross-encoder on live bound candidate cards, in shadow mode. |
| `catalogue_adjudication.py` | Adjudicate a buyer's atomic public question against an archived source proposition. |
| `catalogue_basis.py` | Relate a complete measurement request to the basis of an official column. |
| `catalogue_candidate_plan.py` | Read-only, model-independent candidate observation for anonymous catalogue dialogue. |
| `catalogue_categorical.py` | Independent buyer witnesses for official package membership or an included item identifier. |
| `catalogue_choices.py` | Explicit buyer confirmation of a versioned, public, documented measurement. |
| `catalogue_compiled_fields.py` | Intersect the buyer's untouched question with physically checked source predicates. |
| `catalogue_condition_options.py` | Ask about a buyer-named, unresolved source axis; prove a settled sibling independently. |
| `catalogue_contents.py` | Bind questions about supplied parts to the subject of a manufacturer's contents record. |
| `catalogue_context.py` | Public evidence constraints carried by a named object or the current set of questions. |
| `catalogue_counts.py` | Bind counts to the group a source actually enumerates. |
| `catalogue_defined_field.py` | Verify what a published column measures against an independent raw buyer question. |
| `catalogue_dialogue.py` | Locate catalogue speech acts before selecting facts from a source. |
| `catalogue_document_integrity.py` | Final check of explicitly requested archive issue and market for each citation. |
| `catalogue_family_binding.py` | Resolve a registered family and a separate, source-checked SKU discriminator. |
| `catalogue_field_contracts.py` | Offline, operator-supplied annotations tied to immutable public source records. |
| `catalogue_final_scope.py` | Read-only conflict check for all returned manufacturer rows in a reviewed archive. |
| `catalogue_html_specs.py` | Validate structured manufacturer page rows before using their values in replies. |
| `catalogue_instance.py` | Distinguish a changed physical item from the documented production specification. |
| `catalogue_manual_cells.py` | Prove exact published battery/charger claims from original PDF table cells. |
| `catalogue_material_navigation.py` | A signed merchant product page can offer source rows for an explicit reader choice. |
| `catalogue_native_grounding.py` | Bind a proposed request to source-reviewed words and independently typed literals. |
| `catalogue_native_request.py` | Research-only bridge from an original request into a pinned open archive. |
| `catalogue_nominations.py` | Read local nominations for an immutable catalogue and exact buyer spans. |
| `catalogue_objects.py` | Resolve buyer-named objects before a public catalogue field is evaluated. |
| `catalogue_original_witness.py` | Verify suggested original positions by type before navigating a published source. |
| `catalogue_pdf_panels.py` | Validate published measurements and statements within a PDF's named visual panel. |
| `catalogue_pdf_specs.py` | Resolve measured specifications in ruled manufacturer tables and their nested matrices. |
| `catalogue_precision.py` | Check explicitly required numerical precision against an already cited manufacturer's original. |
| `catalogue_product_document.py` | Bind a published product claim to one visible HTML row or one PDF feature column. |
| `catalogue_property_scope.py` | Resolve explicit property and object references in buyer-supplied premises. |
| `catalogue_quantity_claims.py` | Apply exact typed quantities from an archived product table or statement. |
| `catalogue_question_frames.py` | Bind a buyer's requested relation and operands to an already checked source claim. |
| `catalogue_question_positions.py` | Ordered, bounded public questions with offsets in the unmodified buyer turns. |
| `catalogue_rank_head.py` | Inference for the frozen merchant-only head. Scores order proposals only. |
| `catalogue_reading.py` | Interpret a requested catalogue measurement independently of available cards. |
| `catalogue_record.py` | Bind an explicit request for a source to a particular catalogue record. |
| `catalogue_release.py` | Load an installed set of reviewed catalogue files through the standard CLI. |
| `catalogue_request_model.py` | Source-blind request understanding on the local CPU. |
| `catalogue_reviewed_request.py` | Offline ceiling for a reviewed interpretation of an exact buyer conversation. |
| `catalogue_reviewed_terms.py` | Operator-reviewed readings of a single archived catalogue proposition. |
| `catalogue_scope_certificate.py` | Lossless original-span projection for documentary questions. |
| `catalogue_scope_model.py` | Local row-level applicability scoring for public catalogue shadow evaluation. |
| `catalogue_scoped_objects.py` | Object-specific source and test-condition inheritance for public catalogue questions. |
| `catalogue_source_claims.py` | Locate immutable manufacturer assertions inside their actual HTML structure. |
| `catalogue_source_equivalence.py` | Source-side matching for an independently confirmed owner and buyer-supported scope. |
| `catalogue_source_language.py` | Reviewed public question operators and literal matching from the source ledger. |
| `catalogue_source_measure.py` | A source-verified, nominal measurement with an independently witnessed subject and property. |
| `catalogue_source_relations.py` | Reconstruct scoped compatibility and explicit exclusions from complete source entries. |
| `catalogue_source_table.py` | Locate actual published product titles and complete rows in archived HTML. |
| `catalogue_spans.py` | Plan product questions from the buyer's own text, before looking for evidence. |
| `catalogue_typed_facts.py` | Archived public propositions and literal arguments in an atomic buyer question. |
| `catalogue_withdrawal.py` | Buyer identity withdrawal events, scoped to a named object or the buyer. |
| `check_resume.py` | Run the offline CPU resume acceptance test in a new, isolated directory. |
| `commerce_access.py` | Persistent customer sessions for the local demonstration shop. |
| `commerce_api.py` | Loopback API contract for the versioned demo commerce workflows. |
| `commerce_backup.py` | Online snapshots of the three local commerce databases; restore into a fresh directory. |
| `commerce_catalog.py` | Read-only product and private order snapshots for the simulated shop. |
| `commerce_cli.py` | Local operator commands for demo customers and their private API sessions. |
| `commerce_errors.py` | Expected domain and request errors for the private demo commerce API. |
| `commerce_fulfillment.py` | Mock warehouse manifests and carrier scans scoped to one verified private order. |
| `commerce_handoff.py` | Confirmed, customer-scoped private order handoffs in the existing support queue. |
| `commerce_inventory.py` | Read-only stock answers from validated simulated listing snapshots. |
| `commerce_knowledge.py` | Versioned public specification registry and optional learned evidence selection. |
| `commerce_mixed_authority.py` | Compose separately authorized, read-only order and public catalogue answers. |
| `commerce_private_read.py` | Ground private read-only chat in the authenticated order and its records. |
| `commerce_queries.py` | Customer-scoped, read-only order summaries for the local commerce API. |
| `comparison_request.py` | Admit a physical use request against an identified product's limit contracts. |
| `diagnose_retrieval.py` | Isolate retrieval, reranking and reply checks on the existing unsealed development set. |
| `documented_fields.py` | Recognize a requested object, property and basis for reviewed catalogue fields. |
| `engine.py` | Versioned demo-shop facts, retrieval and conversation routing. |
| `engine_dates.py` | Interpret a date by the event it refers to in a customer question. |
| `evaluate.py` | Measure deterministic facts and evidence independently of answer wording. |
| `evaluate_knowledge.py` | Paired evaluation through the normal HTTP knowledge endpoint on unsealed cases. |
| `evaluate_model_profile.py` | Paired conditional reranking on the enhanced, labeled development groups. |
| `evidence_applicability.py` | Applicability declared by the source of a versioned specification. |
| `generate_data.py` | Rebuild the fictional store and deterministic training pool; evaluate independent hand labels. |
| `gpu_job.py` | Manual 107 job launcher. All mutable files belong to one persistent project root. |
| `inquiry_parts.py` | Find live requests and premises in the original buyer utterance. |
| `lease_archive.py` | Verify a 107 handoff archive and restore it into a fresh run directory. |
| `manual_reviews.py` | Operator decisions for authenticated food-order tickets in the sandbox. |
| `market_purchases.py` | Simulated checkout snapshots kept apart from the public product catalogue. |
| `measurement_contract.py` | Read the requested quantity and its owner independently of catalogue rows. |
| `mine.py` | Build supervised groups from actual snapshot-filtered retrieval candidates. |
| `models.py` | Optional local model adapters. Imports stay off the CPU-only path. |
| `operator_products.py` | Resolve product evidence only from the order and line recorded by an operator item. |
| `order_line_tickets.py` | Confirmed receipt issues for a customer's exact purchased order line. |
| `predict_guidance_slots.py` | Create blind model predictions for the multi-category guidance challenge. |
| `prepare_model_data.py` | Build opt-in synthetic retrieval groups. Only the two allowlisted train files are read. |
| `product_guidance.py` | Evidence-grounded product guidance for the simulated catalog. |
| `public_catalog.py` | Read-only, exact-model answers over a local, versioned source snapshot. |
| `public_page_selection.py` | Short-lived public catalogue context bound to the active installed profile. |
| `public_scope_shadow.py` | Anonymous public-specification diagnostic. Its results never enter a shop reply. |
| `public_turn_receipt.py` | Short-lived receipts for successful anonymous publication-only questions. |
| `purchase_intent.py` | Recognize catalogue questions about a purchase, a part, or an ordinary use. |
| `reviewed_scope.py` | Bind component descriptions to the type and direction of a requested value. |
| `semantic_evidence.py` | Offline, read-only field proposal. The caller owns entity binding and fact rendering. |
| `semantic_measurement.py` | Compositional, closed measurement clauses. Spans refer to the supplied buyer clause. |
| `server.py` | Local HTTP entry point for the demo and GPU-backed workstation. |
| `spec_dialogue.py` | Read-only projection of the product and request established by recent buyer turns. |
| `spec_intent.py` | Small, conservative normalizations for typed specification questions. |
| `spec_operands.py` | Keep the rated product separate from the object currently being measured. |
| `spec_quantities.py` | Parse only explicit measurements for comparisons with a published upper limit. |
| `spec_semantics.py` | 规格语义的 Python 实现。 可从 `fit_direction`、`fit_uses_outer_dimensions` 读取具体处理过程。 |
| `stage_model_profile.py` | Publish a verified train/dev pair to an initialized gpu_job workspace. |
| `support.py` | Local demonstration support tickets. Each operation owns its SQLite connection. |
| `support_cli.py` | Command-line desk for the local demonstration shop. |
| `train.py` | Single-card grouped reranker training; run with --help for the CLI. |
| `train_semantic_evidence.py` | 训练集语义证据的 Python 实现。 可从 `jsonl`、`train` 读取具体处理过程。 |
| `train_support.py` | Durable, checksummed state for the single-process reranker trainer. |
| `transaction_target.py` | Classify which record a single live shipping/refund question asks to consult. |
| `verify_after_sales_inspection.py` | Offline component tests for disputed incoming parcels. All databases are temporary. |
| `verify_aggregate_scope.py` | HTTP regressions for mixed-dimension and counted physical aggregates. |
| `verify_assembly_authority.py` | Public contrast cases for component completion and ownership of a load limit. |
| `verify_assembly_projection.py` | 验证组装投影的 Python 实现。 可从 `AssemblyProjection`、`OriginalModelAssemblyProjection` 读取具体处理过程。 |
| `verify_attribution_attribution.py` | Exercise source, operand and operational evidence attribution by real HTTP. |
| `verify_attribution_service.py` | Loopback checks for copied context, signed settlement, and requested claim scope. |
| `verify_backend.py` | Replay the private commerce workflows over real loopback HTTP and SQLite. |
| `verify_bge_field_shadow.py` | Smoke-test real BGE scoring on three development questions with oracle-bound cards. |
| `verify_business_dates.py` | Repeat five event-time versus inquiry-time checks, using only simulated order records. |
| `verify_business_redteam.py` | 实现本文件所述功能的 Python 模块。 可从 `checks` 读取具体处理过程。 |
| `verify_catalogue_application.py` | Open HTTP probes for operand roles, public resumption and exact deltas. |
| `verify_catalogue_authority.py` | Exercise cross-catalogue subject choices through both public HTTP entry points. |
| `verify_catalogue_reading.py` | Verify direction, bounds, and evidence changes for natural catalogue requests. |
| `verify_catalogue_spans.py` | Buyer-written catalogue checklists and evidence boundaries across public HTTP routes. |
| `verify_contract.py` | HTTP regressions for numeric ranges, continued requests, and partial support. |
| `verify_contributors.py` | Open HTTP checks for attribution of physical quantities to aggregate members. |
| `verify_corpus_runtime.py` | Independent HTTP boundary tests for the version 5 service. |
| `verify_cross_lease.py` | Run a CPU end-to-end 107 backup, new-volume restore, and continuation check. |
| `verify_customer_journeys.py` | Replay customer journeys on isolated HTTP/SQLite and verify guidance model provenance. |
| `verify_dialogue.py` | Open HTTP acceptance probes for product, variant, and operand continuity. |
| `verify_dialogue_application.py` | Harden real HTTP policy routing, payment scope, and load/fit claims. |
| `verify_field_cross_review.py` | Cross-review with independently worded prompts, run after the field model was frozen. |
| `verify_freight_freight.py` | 验证运费运费的 Python 实现。 可从 `HistoricalFreight`、`ModelHistoricalFreight` 读取具体处理过程。 |
| `verify_freight_order.py` | Loopback checks for independent private readings and a public dispatch question. |
| `verify_freight_public_scope.py` | Keep a stated load on its own support and honor the one adopted request. |
| `verify_freight_subquestions.py` | Check independently stated evidence needs and how premises attach in a turn. |
| `verify_fulfillment.py` | Offline red-team regression for imported parcel manifests and their after-sales occupancy. |
| `verify_guidance.py` | Score independently authored product-guidance development cases, including abstention. |
| `verify_guidance_scope.py` | Development regressions for item editions and measurements belonging to a person. |
| `verify_identity_authority.py` | Public regressions for source model declarations and intentional lookup. |
| `verify_identity_scope.py` | Exercise source roles and model confirmation through the local HTTP service. |
| `verify_instance_scope.py` | Model-level data cannot establish the condition of a modified individual product. |
| `verify_intent_public_intent.py` | Check utterance ownership, in-context nominal values and carried operation scope. |
| `verify_intent_signed_intent.py` | Read authorized order facts only for the requested private business purpose. |
| `verify_lease_fallback.py` | Check 107 lease backup when the newest checkpoint is damaged at the cutoff. |
| `verify_manufacturer_load.py` | Exercise the physical scope of a published single-shelf load rating. |
| `verify_matcher_catalogue_questions.py` | Replay all authored brand questions through HTTP and check versioned references. |
| `verify_matcher_runtime.py` | Exercise new source, clarification and import paths through the shipped service. |
| `verify_measurement_owner.py` | Verify that adopting an inquiry does not adopt another person's operands. |
| `verify_mixed_requests.py` | Exercise separate catalogue questions and transaction gates through public HTTP. |
| `verify_model_confirmation.py` | Replay a buyer's exact model confirmation after a source-aware clarification. |
| `verify_object_scope.py` | Public development pairs for prior measurements attached to the wrong object. |
| `verify_operands_operands.py` | Cross-entrypoint regressions for assigning each measured value to an object. |
| `verify_operands_service.py` | Run the public subquestion and paid-amount checks through loopback HTTP. |
| `verify_operation_requests.py` | Public HTTP checks of comparison admission across four physical contracts. |
| `verify_operation_transition.py` | Exercise operation changes across turns and independent sibling requests. |
| `verify_order_order_focus.py` | Check which amount an authenticated buyer asks for across short clauses. |
| `verify_order_provenance.py` | Check that each public claim uses the right actor, operand and evidence. |
| `verify_order_scope.py` | Check explicit quote roles and small support parts through both public interfaces. |
| `verify_order_service.py` | Loopback checks for oral settlement, freight, and approval scope. |
| `verify_parcel_group_measurements.py` | Public HTTP contrasts for complete, dimensioned group measurements. |
| `verify_parcel_signed_intent.py` | Signed HTTP contrasts for checkout eligibility, saved cases and order state. |
| `verify_payment_amounts.py` | Verify authorized amount scopes against demo order and refund ledger evidence. |
| `verify_physical_context.py` | Replay paired physical contexts through both public HTTP entry points. |
| `verify_physical_operations.py` | Cross-product contrasts for result predicates and current measured operands. |
| `verify_physical_physical.py` | Real HTTP comparisons with explicit operand and evidence scope. |
| `verify_physical_service.py` | Loopback checks for reported questions and signed colloquial order enquiries. |
| `verify_private_private.py` | Real HTTP checks for conversational statements of signed purchase and refund queries. |
| `verify_private_requests.py` | Check current request provenance and operation limits through both HTTP routes. |
| `verify_product.py` | Run local customer-journey checks without opening the sealed evaluation set. |
| `verify_public_lookup.py` | Exercise bound lookup nouns and preserve the existing authority boundaries. |
| `verify_public_requests.py` | Real HTTP checks for active subrequests, order ownership and load targets. |
| `verify_public_runtime.py` | Exercise source-backed specifications on the regular loopback HTTP entry points. |
| `verify_purchase_evidence.py` | Check that natural purchase questions follow applicable catalogue records. |
| `verify_real_catalog.py` | Real source catalogue parity across HTTP and signed order boundaries. |
| `verify_reported_measure.py` | Verify that a copied statement cannot become an observed amount on adoption. |
| `verify_reranker_use.py` | 实现本文件所述功能的 Python 模块。 可从 `TracedShop`、`gold_checks` 读取具体处理过程。 |
| `verify_scope_scope.py` | Verify each answer against the actual operation, product, and selected amount. |
| `verify_scope_service.py` | HTTP checks for coordinated requests and authenticated transaction intent. |
| `verify_semantic_evidence.py` | Diagnose field routing on dev with oracle product and variant, independently of HTTP. |
| `verify_signed_authority.py` | Publicly authored matched checks for evidence scope in authorized order chat. |
| `verify_signed_current.py` | Read only the current, requested private order topics in natural language. |
| `verify_signed_milestones.py` | Signed HTTP comparisons of observable carrier milestones and warehouse receipt. |
| `verify_signed_parcels.py` | Verify signed transport targets over real HTTP and authorized order snapshots. |
| `verify_signed_projection.py` | Signed HTTP control set for current actions and saved-case identifiers. |
| `verify_signed_resumption.py` | 实现本文件所述功能的 Python 模块。 可从 `SignedResumption`、`OriginalModelSignedResumption` 读取具体处理过程。 |
| `verify_signed_routing.py` | Keep existing claim lookups, new actions, and invoice eligibility separate. |
| `verify_signed_snapshots.py` | Signed HTTP tests for separate order dates and actual service status. |
| `verify_workflow_binding.py` | Exercise live requests, independent parts, and public transaction gating. |

### 数据与资源

| 文件或目录 | 用途 |
| --- | --- |
| `native-catalogue-profile.json` | 原始商品目录属性记录。可查看 `schema`、`catalogues`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
