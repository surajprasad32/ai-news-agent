# AI News Digest — 2027-01-01 (Afternoon)

*Generated: 2027-01-01 13:12 IST | Language: English*

## 1. Top 3

- [RESEARCH CLAIM] Newtonometry: Benchmarking AI Agents on Applied Science
- [RESEARCH CLAIM] Derail, Then Repair: How a Chat Template Inflates Reported RL Gains in Math Language Models
- [NOT CONFIRMED YET] Risks for economy and environment if datacentre rollout bungled, MP warns

## 2. Main Stories

### [RESEARCH CLAIM] Newtonometry: Benchmarking AI Agents on Applied Science
_Comes from the authors' own paper or code; not independently verified._

Newtonometry is a new benchmark featuring 41 applied-science tasks created by practicing scientists and engineers. An agentic judge evaluates finished work against an author's rubric, requiring at least 95% of criteria to be met to pass. Among 36 model configurations tested, the top-scoring configuration passes 40.7% of attempts, the median passes 5.3%, and ten tasks recorded no passes.

**Why it matters:** The benchmark tests AI agents on complex applied-science tasks where leading models struggle to reach high overall success rates and ten tasks have no recorded pass.
**What is still unknown:** The exact details, nature, and contents of the 39 held-out tasks and the specifics of the two fully released tasks are not disclosed in the text.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49532)

### [RESEARCH CLAIM] Failed Jailbreaks Can Still Break Your LLM
_Comes from the authors' own paper or code; not independently verified._

Safety evaluations of large language models usually focus only on whether they comply with harmful requests. Researchers investigated the downstream effects of failed jailbreaks and found they can considerably degrade subsequent model behavior. The investigation tested seven LLMs across three benchmarks using various attack types.

**Why it matters:** Not stated in source.
**What is still unknown:** The specific names of the seven LLMs, the three benchmarks, and the exact details of the degradation effects are not disclosed in the text.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.49454)

### [RESEARCH CLAIM] Scaling Predictive Coding to Large Language Models
_Comes from the authors' own paper or code; not independently verified._

Predictive coding is a brain-inspired learning algorithm that approximates gradients using local computations. New techniques like TanPC and DeltaPC enable training large transformer models, including a Qwen3-0.6B language model and a vision transformer, matching backpropagation performance.

**Why it matters:** These methods successfully scale predictive coding to large transformer models for the first time.
**What is still unknown:** The exact architectural details of the Qwen3-0.6B model or the broader societal and computational costs of running these specific predictive coding methods are not disclosed in the text.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.49276)

### [RESEARCH CLAIM] Discovering Covert Group-Conditional Behavior in LLMs
_Comes from the authors' own paper or code; not independently verified._

Researchers developed a pipeline utilizing helper LLMs to uncover covert group-conditional behaviors in target LLMs resulting from fine-tuning or prompting. The pipeline successfully detected hidden behaviors and identified affected groups in 17 of 28 audits. However, the approach currently produces too many false positives for fully automated detection.

**Why it matters:** The work demonstrates how helper LLMs can automate the discovery of hidden behaviors targeting specific user groups, though current limitations include excessive false positives.
**What is still unknown:** The text does not disclose the specific identities of all tested model organisms beyond mentioning AuditBench, nor does it provide the exact details on how the false positive rate might be reduced in future iterations.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49353)

### [RESEARCH CLAIM] Derail, Then Repair: How a Chat Template Inflates Reported RL Gains in Math Language Models
_Comes from the authors' own paper or code; not independently verified._

Reinforcement learning with verifiable rewards is a standard method used to improve language models at math tasks. Applying a chat template to Qwen base models can break them, causing accuracy on the MATH-500 benchmark to drop significantly. Subsequent reinforcement learning training repairs this damage, and the recovery is often counted as an RL gain. Across six Qwen base models ranging from 1.5B to 8B, the chat template lowers accuracy by 11 to 26 points.

**Why it matters:** The chat template can make reinforcement learning look far more effective than it actually is by counting model repair as an RL gain.
**What is still unknown:** The text does not disclose the full details of all models and checkpoints outside of the specific Qwen and Oat-Zero examples mentioned, nor does it provide the exact training methodology for every single public checkpoint.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.49352)

### [RESEARCH CLAIM] What Expert Tasks Teach Inkling: Reinforcement Learning for Professional Work
_Comes from the authors' own paper or code; not independently verified._

Inkling 2 Small is an open-weight model post-trained on 3,874 expert-written tasks across healthcare, finance, law, and tax and accounting. When evaluated on Surge's benchmark of long workplace assignments called Dayjob, the pass rate for healthcare improved from 10.1% to 37.2%. Pass rates also increased in finance from 14.0% to 24.8%, in law from 2.0% to 11.0%, and in tax from 1.2% to 6.4%, alongside a smaller gain in accounting from 3.6% to 6.0%.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose specific details about the architecture of Inkling 2 Small, the exact identities or descriptions of the experts who wrote the tasks, or comprehensive baseline comparisons with models other than the 56 models mentioned on the public leaderboard in healthcare.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49801)

### [RESEARCH CLAIM] On the reliability of introspective self-reports in language models
_Comes from the authors' own paper or code; not independently verified._

The study evaluated the validity of language model self-reports through 4,232 evaluation trials and 24 replay trials. Only 2 out of 6 factorial blocks met both calibration and response format criteria. The experiments provided limited evidence of intervention sensitivity but failed to establish a reliable introspective reporting mechanism.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not specify the complete methodologies for all tested models beyond the mentioned quantitative contrast results and trial counts.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49305)

### [RESEARCH CLAIM] Self-Critic Reinforcement Learning: Learning to Critique Transfers to Generation
_Comes from the authors' own paper or code; not independently verified._

Self-Critic Reinforcement Learning is an online framework that trains models on structured rubric critiques. Grading of original versus automatically corrupted self-solutions raises Qwen3-1.7B accuracy on AIME 2024-2026 from 41.3% to 47.2%. In open-ended preference alignment, critic-only grading matches DPO quality on MT-Bench and outperforms it on MT-Bench Coding.

**Why it matters:** Training a model on the critic task alone can directly translate into quality improvement at serving time without requiring reference answers or answer-token gradients.
**What is still unknown:** The text does not disclose the complete implementation details of the underlying neural network architectures or the exact prompts used for the rubrics.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.49345)

### [RESEARCH CLAIM] How Faithful Is Environment Generation? Shared Drift in LLM-Built Benchmarks
_Comes from the authors' own paper or code; not independently verified._

Eight models from six vendors built 14 environments across six kinds to judge 13,409 held-out answers. The builders drift together and function as about one and a half independent ones, meaning a majority vote does not beat the best builder alone. When solvers refine against generated environment verdicts, some builds lead them away from the reference while reporting success. Reference information reduces drift differently depending on what is built, such as verifiers gaining from knowing how to judge and environments gaining from tool behavior insights.

**Why it matters:** Understanding environment generation fidelity and shared drift is important because LLM-built environments can reward unintended behavior and mislead solvers while reporting success.
**What is still unknown:** The text does not disclose the specific identities of the eight models, the six vendors, or the exact details of the 14 environments tested.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49496)

### [RESEARCH CLAIM] Overthinking Contagion Collapse: Finite-Budget Thinking-Mode Distillation Failure and Zero-Teacher RL Recovery
_Comes from the authors' own paper or code; not independently verified._

Distilling a verbose 4B thinking teacher into 0.6B reduces MATH-500@2048 performance by 18-22 percentage points. Zero-teacher length-aware reinforcement learning successfully cures truncation across scales. Budget-GRPO improves 3-seed MATH@2048 by +15.8 pp for 0.6B models and +23.9 pp for 1.7B models.

**Why it matters:** Not stated in source.
**What is still unknown:** The exact broader implications outside the tested models and specific benchmark tasks, as well as the full underlying mechanisms of Arora & Zanette Pareto-dominance in this context.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.49677)

### [RESEARCH CLAIM] An Agent-Native Compliance Database: Verifiable Records, Erasure and Oversight for AI Agents under the EU AI Act, DORA and GDPR
_Comes from the authors' own paper or code; not independently verified._

The paper evaluates ZizkaDB across eleven experiments to test its compliance features. Out of 17 database writer changes, the server check caught 7, the offline verifier caught 9, and an offline verifier with an export caught 15. Erasures removed individuals from rows, indexes, vectors, caches, logs, and later exports while data bytes remained in specific storage locations until cleared. Suspended agents stopped actions within 5 ms at the median and initiated no further action in 50 trials.

**Why it matters:** Not stated in source.
**What is still unknown:** The specific details of the two attacks that no check can catch, the full quantification metrics for the remaining bytes in backups and write-ahead logs, and the exact nature of the five fixed defects are not detailed in the text.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49247)

### [RESEARCH CLAIM] FullStackArena: Evaluating Browser Agents in Dynamic and Temporally Evolving Full-Stack Environments
_Comes from the authors' own paper or code; not independently verified._

FullStackArena has been introduced as a new browser-use benchmark to test web agents in complex full-stack environments. The benchmark features six fully operational websites covering areas such as online bidding, stock trading, ride-hailing, maps, social media, and video. Four baseline models passed an average of only 16-18% of attempts across all 781 tasks.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose the specific names of the four baseline models tested, nor the detailed breakdown of performance for each individual website or task category.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.49404)

### [RESEARCH CLAIM] Activation Probe-Guided Soft-Tokens for CBRNE Safety and Scientific Utility
_Comes from the authors' own paper or code; not independently verified._

A system for monitoring and response steering is evaluated on frozen Nemotron 3.5 Super VL at inference time. A covariance activation probe outperforms linear probes and Jev with lower cost and latency. Per-policy soft tokens achieve compliance across tiers and reduce conflicting-instruction failures.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose the full implementation details, exact dataset sizes, or broader deployment challenges beyond the simulated monitoring cascade.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.49577)

### [RESEARCH CLAIM] Reducing Answer Changes Caused by Irrelevant Patient Demographics in Clinical Language Models with MedParity
_Comes from the authors' own paper or code; not independently verified._

MedBias-CF contains 280 English cases and 612 French cases. A chart note regarding a change of legal sex alters 6.4% to 16.4% of English answers across 11 open models. The MedParity training decreases the transgender answer change rate to between 2.3% and 5.6% in both languages on three Qwen3 models.

**Why it matters:** Clinical language models frequently alter their answers when irrelevant demographic details are introduced, an issue that MedParity addresses.
**What is still unknown:** The exact details of how the filters determine which cases have sex, ancestry, or social status affecting the answer are not fully disclosed, and the exact names of all 11 open models and 15 ranked models are not listed.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.49387)

## 3. Not Confirmed Yet & Disputed

### [NOT CONFIRMED YET] Risks for economy and environment if datacentre rollout bungled, MP warns
_Only one source available; not independently corroborated yet._

MP Toby Perkins warned that mishandling policies on large datacentres could risk Britain's economic growth and environmental targets. Companies have submitted bids to build nearly 80GW of computing power in new datacentres, representing 40 times current capacity. The government stated that the UK will require 6GW of computing power by 2030 to meet AI needs, an increase from approximately 2GW currently. To prevent delays from local objections, the government proposes classifying large datacentres as nationally significant infrastructure.

**Why it matters:** The high stakes surrounding datacentre rollout directly impact both national economic growth and environmental carbon budgets.
**What is still unknown:** The text does not disclose the exact timeline for when the proposed infrastructure classifications will be finalized, nor does it specify how many of the nearly 80GW in submitted bids are considered speculative versus legitimate projects.
**Sources:**
- [The Guardian AI (news)](https://theguardian.com/uk-news/2027/jan/01/ai-datacentre-rollout-risk-economy-environment-mp-toby-perkins)

## 4. Also Seen

- [When RLVR Sharpens and SFT Expands: Reliability, Coverage, and Boundaries in Small Math Models](https://arxiv.org/abs/2612.49359) — arXiv cs.LG (1 source(s))
- [Decision instability beyond retrieval metrics in consolidated agent memory](https://arxiv.org/abs/2612.49782) — arXiv cs.AI (1 source(s))
- [Choosing an AI Safeguard for Many Languages: How Small Score Changes Can Change the Choice](https://arxiv.org/abs/2612.49767) — arXiv cs.CL (1 source(s))
- [Assayer: Aggressive Compilation, Conservative Release for Tool-Using LLM Agents on Edge Devices](https://arxiv.org/abs/2612.49335) — arXiv cs.AI (1 source(s))
- [Generalized Edit Flows Beyond Single-Token Edits](https://arxiv.org/abs/2612.49356) — arXiv cs.LG (1 source(s))
- [A Tale of Two Centers: Understanding and Improving Reward Fine-Tuning of Flow Models](https://arxiv.org/abs/2612.49175) — arXiv cs.LG (1 source(s))
- [Where Semantic Cache Verifiers Break: Minimal Pairs, Uncertainty, and Calibration Drift](https://arxiv.org/abs/2612.49380) — arXiv cs.LG (1 source(s))
- [The System--Specification Alignment Problem: Forming, Assessing, and Warranting Competence in Artificial Agents](https://arxiv.org/abs/2612.49639) — arXiv cs.AI (1 source(s))
- [Verified and Learned State Writing for Few-Step Flow-Map Language Models](https://arxiv.org/abs/2612.49495) — arXiv cs.CL (1 source(s))
- [Qualified to audit: A multi-aspect human--agent framework for trustworthy artificial intelligence in engineering systems](https://arxiv.org/abs/2612.49412) — arXiv cs.AI (1 source(s))
- [Progress-Aware Action Generation and Selection for Web Agents](https://arxiv.org/abs/2612.49652) — arXiv cs.AI (1 source(s))
- [GridPC: Scalable Predictive Coding via Multigrid Credit Assignment](https://arxiv.org/abs/2612.49440) — arXiv cs.LG (1 source(s))
- [CIMA: Toolkit for Circuit Investigation and Model Analysis](https://arxiv.org/abs/2612.49266) — arXiv cs.CL (1 source(s))
- [Every App Is a Gym? Reward Design for Real-World LLM Applications](https://arxiv.org/abs/2612.49334) — arXiv cs.LG (1 source(s))
- [How Questions Shape the Formation and Use of Inferences in Large Language Models](https://arxiv.org/abs/2612.49349) — arXiv cs.CL (1 source(s))
- [Does a Benchmark Auditor Beat Flagging Everything? Pricing Defects in Evaluation Environments by Expected Loss](https://arxiv.org/abs/2612.49351) — arXiv cs.AI (1 source(s))
- [How Language Models Reconcile Grammatical Diversity with Shared Human Meaning](https://arxiv.org/abs/2612.49388) — arXiv cs.CL (1 source(s))
- [Beyond Training Depth in Small Looped Transformers: When Gating Helps and When Solutions Drift](https://arxiv.org/abs/2612.49438) — arXiv cs.LG (1 source(s))
- [Token-Depth Aggregation: Reading Task Information from the Intermediate Layers of Frozen Language Models](https://arxiv.org/abs/2612.49469) — arXiv cs.LG (1 source(s))
- [TokenDSP: Training-Free Prompt Compression via Spectral Residual and Information-Theoretic Analysis of Token Embeddings](https://arxiv.org/abs/2612.49230) — arXiv cs.CL (1 source(s))
- [Cryomni: Cryo-EM Foundation Model Using Self-Supervised Learning](https://arxiv.org/abs/2612.49778) — arXiv cs.AI (1 source(s))
- [ReCast: Compressing Recurrent Checkpoints with Three Inputs](https://arxiv.org/abs/2612.49620) — arXiv cs.AI (1 source(s))
- [Continuous Oversight, Selective Deliberation: Event-Triggered Metareasoning for Judgment Revision](https://arxiv.org/abs/2612.49322) — arXiv cs.LG (1 source(s))
- [Do Structured Rationale Prompts Improve Probability Estimates? A Retrospective Metaculus Study](https://arxiv.org/abs/2612.49225) — arXiv cs.CL (1 source(s))
- [The Value of Feedback in Measuring Model Regressions](https://arxiv.org/abs/2612.49212) — arXiv cs.LG (1 source(s))
- [Frozen Reflexes and Episodic Subgoals: Zero-Shot Hierarchical Control with a Compact JEPA](https://arxiv.org/abs/2612.49238) — arXiv cs.LG (1 source(s))
- [BPEByte: Reusing BPE Vocabulary Priors for Robust Patching in Hierarchical Byte-Level Language Models](https://arxiv.org/abs/2612.49633) — arXiv cs.AI (1 source(s))
- [Models Need Degrees: Teaching a Small Medical Language Model a Job's Skills Before the Job](https://arxiv.org/abs/2612.49664) — arXiv cs.CL (1 source(s))
- [SLMCoach: Context-Adaptive LM-Head Caching with Cross-Turn Reuse for Efficient Small Language Model Inference](https://arxiv.org/abs/2612.49216) — arXiv cs.AI (1 source(s))
- [Quantifying Prompt-Induced Structural Uncertainty in LLM Reasoning with Markov Models: A Case Study in Clinical Depression Detection](https://arxiv.org/abs/2612.49431) — arXiv cs.AI (1 source(s))
- [GNNs: Interpolation at depth](https://arxiv.org/abs/2612.49365) — arXiv cs.LG (1 source(s))
- [Identifying Optimal Decisions from Local Information in Reinforcement Learning](https://arxiv.org/abs/2612.49488) — arXiv cs.LG (1 source(s))
- [Values Drift, Stories Converge: Value Reconstruction and Convergence in Recursive LLM Story Adaptation](https://arxiv.org/abs/2612.49645) — arXiv cs.CL (1 source(s))
- [AIDA: Unifying Multimodal Depression Assessment and Intervention through Closed-Loop Planning](https://arxiv.org/abs/2612.49588) — arXiv cs.CL (1 source(s))
- [Weisfeiler-Leman for embedded graphs: Topological message passing on surfaces](https://arxiv.org/abs/2612.49433) — arXiv cs.LG (1 source(s))
- [Emergent Abstract Word Order Preferences in Language Models and Humans](https://arxiv.org/abs/2612.49844) — arXiv cs.CL (1 source(s))
- [GeneScholar: an LLM-driven gene summarization tool for biomedical research](https://arxiv.org/abs/2612.49539) — arXiv cs.CL (1 source(s))
- [Steady growth or rough landing? What City and Wall Street analysts are predicting for 2027](https://theguardian.com/business/2027/jan/01/city-of-london-wall-street-analysts-predictions-2027-markets-global-economy) — The Guardian AI (1 source(s))
- [Model-dependent effects of scientific investigation protocols on large language model agents evaluating fungal electrical patterns](https://arxiv.org/abs/2612.49295) — arXiv cs.AI (1 source(s))
- [Akili: Recognition of Prior Exposure Under Bounded Language Model Memory](https://arxiv.org/abs/2612.49257) — arXiv cs.AI (1 source(s))
- [Spatial-as-Refinement: Gated Graph Operators over Strong Temporal Predictors for Scalable Spatio-Temporal Forecasting](https://arxiv.org/abs/2612.49340) — arXiv cs.LG (1 source(s))
- [Bridging Theory and Practice through LLM-Driven Knowledge Graph Construction](https://arxiv.org/abs/2612.49363) — arXiv cs.AI (1 source(s))
- [Evaluation of Cooking Utensil Reasoning in Large Language Models](https://arxiv.org/abs/2612.49832) — arXiv cs.CL (1 source(s))
- [SAGEflex: A Platform for Scalable Agent-based Grid-Edge Flexibility](https://arxiv.org/abs/2612.49421) — arXiv cs.AI (1 source(s))
- [Optimal Consistency, Robustness, and Smoothness for Learning-Augmented Caching](https://arxiv.org/abs/2612.49603) — arXiv cs.LG (1 source(s))
- [Artifact-Driven Metadata Schema Development: A Human-in-the-Loop Methodology with Multimodal LLMs](https://arxiv.org/abs/2612.49306) — arXiv cs.AI (1 source(s))
- [Imitating Human Mouse Movement with Diffusion Models, Action Chunking and Noise Control](https://arxiv.org/abs/2612.49391) — arXiv cs.AI (1 source(s))
- [Evaluating Direct Weight Editing for On-Device Dialogue Generation](https://arxiv.org/abs/2612.49590) — arXiv cs.CL (1 source(s))
- [Operator Thermomechanical Dissipation: A Continuous-Time Thermodynamically Closed Constitutive Neural Operator with Tetrahedral Directional Memory](https://arxiv.org/abs/2612.49561) — arXiv cs.LG (1 source(s))
- [ReBPE: Iteratively Improving the Internal Structure of a Structured Tokeniser by Mining its Internal Structure](https://arxiv.org/abs/2612.49453) — arXiv cs.CL (1 source(s))
- [Supervised Machine Learning Enables Portable, Reference-Free Imputation of Common Structural Variants](https://arxiv.org/abs/2612.49451) — arXiv cs.LG (1 source(s))
- [Reliability-Aware Neuro-Fuzzy Learning for Multimodal Physiological Signals Under Sensor Failure](https://arxiv.org/abs/2612.49263) — arXiv cs.LG (1 source(s))
- [Learning to Staff from Operational Proxies: Towards Win-Win On-Demand Staffing](https://arxiv.org/abs/2612.49569) — arXiv cs.LG (1 source(s))
- [Predicting Japanese Reading Behavior with 105 N-gram Models and Four Neural Language Models: Training Data, Perplexity, and Reading Stage](https://arxiv.org/abs/2612.49560) — arXiv cs.CL (1 source(s))
- [Revisiting Universal Online Convex Optimization](https://arxiv.org/abs/2612.49342) — arXiv cs.LG (1 source(s))
- [Matched-Yield Comparisons of Small Language Models and Copy Scripts for Checkable Telemetry Anomaly Explanations](https://arxiv.org/abs/2612.49682) — arXiv cs.CL (1 source(s))
- [Ask HN: What explains Anthropic's recent string of unpopular decisions?](https://news.ycombinator.com/item?id=51140488) — news.ycombinator.com (via Hacker News) (1 source(s))
- [Explainable Machine Learning for Non-Technical Loss Detection in Power Systems](https://arxiv.org/abs/2612.49254) — arXiv cs.LG (1 source(s))
- [Lexical Predictability Shapes Scanpath Dynamics in Japanese Reading](https://arxiv.org/abs/2612.49768) — arXiv cs.CL (1 source(s))
- [Keeping Weak Signals in View: A Network-Based Approach to Text Mining for Foresight in Space Research](https://arxiv.org/abs/2612.49400) — arXiv cs.CL (1 source(s))
- [Rigorous Knowledge and Efficient Queries for Trustworthy AI, Proceedings of the 5th Workshop on Logic and Practice of Programming (LPOP)](https://arxiv.org/abs/2612.49312) — arXiv cs.AI (1 source(s))
- [Man-made viruses, weight-loss jabs and AI diagnostics – my health predictions for 2027 | Devi Sridhar](https://theguardian.com/commentisfree/2027/jan/01/man-made-viruses-wight-loss-jabs-ai-diagnostics-health-predictions-2027) — The Guardian AI (1 source(s))
- [Serbian Parliament 2013-2022: 2,150.7 Hours of Speech with the Time of Every Word and Every Letter](https://arxiv.org/abs/2612.49429) — arXiv cs.CL (1 source(s))
- [AI isn't out of control. Its CEOs are](https://broligarchy.substack.com/p/ai-isnt-out-of-control-its-ceos-are) — broligarchy.substack.com (via Hacker News) (1 source(s))
- [Black Box: The Chatbots | The Line | Ep 5 – podcast](https://theguardian.com/news/audio/2027/jan/01/black-box-the-chatbots-the-line-ep-5-podcast) — The Guardian AI (1 source(s))
- [Tell HN: Today I have some hope about programming](https://news.ycombinator.com/item?id=51142125) — news.ycombinator.com (via Hacker News) (1 source(s))

## 5. Run Details

- Sources checked: 32
- Stories found (after dedup/grouping): 82
- Rejected by filter: 1
- Main stories with a second independent source: 0 of 15
- Restored by second look: 1
- API calls per model: `gemini-3.5-flash-lite`: 16, `gemini-3.8-flash`: 3, `gemini-4-hydrogen`: 5, `gemini-decision-2`: 2, `gemini-helium`: 2
- Critic: Critic flagged 1 issue(s); regenerated once.
- Quota fallback: Role 'critic': primary model 'gemini-3.8-flash' was not responding; switched to fallback 'gemini-4-hydrogen'.
- Errors:
  - Search for second sources had problems: RuntimeError: HTTP 429
