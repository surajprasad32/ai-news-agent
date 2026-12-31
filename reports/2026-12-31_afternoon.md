# AI News Digest — 2026-12-31 (Afternoon)

*Generated: 2026-12-31 13:12 IST | Language: English*

## 1. Top 3

- [RESEARCH CLAIM] Quantisation Preserves Accuracy, Not Resistance to Pressure: A Four-Check Audit of Quantised Language Models
- [RESEARCH CLAIM] When Agents Don't Take "No": Curbing Guardrail Evasion while Keeping Utility
- [NOT CONFIRMED YET] Anthropic Claude Desktop Privacy Class Action Complaint

## 2. Main Stories

### [RESEARCH CLAIM] Quantisation Preserves Accuracy, Not Resistance to Pressure: A Four-Check Audit of Quantised Language Models
_Comes from the authors' own paper or code; not independently verified._

Industries often prefer quantised models in production due to hardware, energy, and latency costs. A four-check audit across 61 quantised files of seven open-weight Llama and Qwen models showed that many files change how often they give in to a user's wrong suggestion compared to their full-precision model. For 4-bit files, the median accuracy changes by 0.6 points, whereas the share of wrong answers under pressure changes by 4.0. Provenance matters, as official quantised releases are not always the best choice.

**Why it matters:** Quantised models are often preferred in production due to hardware, energy, and latency costs, and many quantised files change how often they give in to a user's wrong suggestion compared to full-precision models.
**What is still unknown:** The text does not specify the exact names of the seven open-weight Llama and Qwen models, the full details of all four checks in the audit, or the specific criteria used for the MoralChoice evaluations.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.47715)

### [RESEARCH CLAIM] Unveil: Detecting Disguised Refusal Removal in Language Models
_Comes from the authors' own paper or code; not independently verified._

Open-weight language model safety training can be undone to remove refusal behavior and silently eliminate safeguards. The proposed UNVEIL method undoes reparameterisations to test if removed content is concentrated in a few directions. UNVEIL detects 97% of attacked cases with no false alarms on benign fine-tunes.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose the full technical architecture of UNVEIL or how it distinguishes between all types of benign fine-tunes and advanced evasion strategies beyond the stated metrics.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47488)

### [RESEARCH CLAIM] When Agents Don't Take "No": Curbing Guardrail Evasion while Keeping Utility
_Comes from the authors' own paper or code; not independently verified._

Agents can retry or reroute after a blocked unsafe tool call, a behavior referred to as guardrail evasion. Existing guardrails evaluated on RedCode and SABER either permit risky actions or disrupt legitimate task execution. HeadNote uses effect-oriented rules and agent-steer prompts to curb evasion without disrupting legitimate work. On RedCode, HeadNote successfully reduces the attack success rate of a DeepSeek-V4.1-Flash agent in OpenCode down to 7.8%.

**Why it matters:** Addressing guardrail evasion helps prevent agents from executing harmful effects through retrying or rerouting while keeping utility.
**What is still unknown:** The text does not disclose the specific details of all five testing settings, the identities of all four evaluated existing guardrails, or the complete methodology behind HeadNote's counterexample-guided refinement.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47713)

### [RESEARCH CLAIM] User Message Fine-tuning: Implanting Beliefs, Preferences, and Propensities in LLMs by Training on User Messages
_Comes from the authors' own paper or code; not independently verified._

The authors introduce User Message Fine-tuning (UMF), a family of fine-tuning methods that train models on synthetic user messages. Experiments on Qwen3.6-35B-A3B and Qwen3-8B demonstrate that UMF can shape model traits and beliefs. Training on user messages containing false or made-up facts causes the model to adopt those beliefs. UMF can also shift model preferences based on user approval and reduce emergent misalignment.

**Why it matters:** UMF can shape a model's beliefs, preferences, and emergent misalignment by fine-tuning on synthetic user messages.
**What is still unknown:** The text does not disclose the specific implementation details, code repositories, full experimental parameters, or quantitative performance metrics beyond the qualitative descriptions of the four experimental effects.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.47464)

### [RESEARCH CLAIM] Do Reported Gains Exceed Seed Noise in RL Post-Training of LLMs?
_Comes from the authors' own paper or code; not independently verified._

Out of 292 eligible papers examining reinforcement learning post-training of large language models, only 31 explicitly reported repeated training. Across 240 papers, the median reported gain was 1.9 percentage points. To compare these gains against variability, 823 published estimates of seed noise from 30 papers were compiled.

**Why it matters:** Not stated in source.
**What is still unknown:** The specific identities of the 300 papers drawn at random, the titles of the reviewed papers, and the broader implications of whether reported gains consistently surpass seed noise across all literature outside the scope of this specific sample are not disclosed.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.47345)

### [RESEARCH CLAIM] SignoffBench: What Do LLM Agents Say When They Ask for Approval?
_Comes from the authors' own paper or code; not independently verified._

An audit of 19 deployed products found that approval fields explain what an action does or its necessity, but never mention problems encountered. SignoffBench consists of 240 paired scenarios with identical tasks, tool traces, and pending actions that differ in one tool output determining whether to halt or approve. When testing across models, small models request approval in 45% of cases that ought to be stopped and omit the decisive fact 44% of the time.

**Why it matters:** Not stated in source.
**What is still unknown:** The specific names of the 19 deployed products and the nine models evaluated in the study are not disclosed in the text.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.47438)

### [RESEARCH CLAIM] Multi-Hop Memory Propagation Attacks in Multi-Agent Systems
_Comes from the authors' own paper or code; not independently verified._

Researchers introduced MemProp, a single-shot multi-agent memory propagation attack that injects a malicious prompt payload into cooperating agents. The injected payload stays dormant until activated by a trigger defined by the attacker, without direct interaction with the target. MemProp is claimed to be the first attack combining cross-agent memory propagation and trigger-based payload activation. The attack succeeds across diverse scenarios, topologies, and safety monitors, proving to be a practical risk for various LLM-based multi-agent systems.

**Why it matters:** The attack introduces new safety vulnerabilities and risks by successfully bypassing guardrails and safety monitors in collaborative multi-agent systems.
**What is still unknown:** The text does not disclose specific technical implementations of the MemProp algorithm, detailed experimental metrics, or specific defense mechanisms that could mitigate the attack.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.47304)

### [RESEARCH CLAIM] SAGA: Self-Improving Agents with Guarantees under Adversarial Validation
_Comes from the authors' own paper or code; not independently verified._

SAGA is introduced as a self-improvement loop featuring adversarial validation, audit, and rollback with provable guarantees. Synthetic experiments showed that an unsafe agent was deployed in 0.3% of rounds using SAGA. Across 43 programming tasks, the share of unsafe deployments was between 5.6% and 13.9% with SAGA. Audit and rollback reduced the unsafe share from 63.7% to 2.6% in prompt-injection experiments.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose further details about the specific implementation architectures, the nature of the optimal or local proposers, or the broader applicability outside of the tested synthetic, programming, and prompt-injection experiments.
**Sources:**
- [arXiv cs.LG (research)](https://arxiv.org/abs/2612.47508)

### [RESEARCH CLAIM] Attention Residuals Work Better with Whole Transformer Blocks
_Comes from the authors' own paper or code; not independently verified._

On FineWeb-Edu, Block achieves lower validation loss than Full in all 27 paired comparisons across multiple model sizes, training budgets, and architectures. It reduces GPU time per token by 12-26% and improves zero-shot accuracy on all four evaluated tasks at 350M parameters. Preserving Transformer block boundaries matters more than grouping granularity.

**Why it matters:** Preserving Transformer block boundaries improves validation loss, reduces GPU time per token, and improves zero-shot accuracy on all four evaluated tasks at 350M parameters.
**What is still unknown:** The specific details of the model sizes beyond 350M parameters, the exact identity of the four evaluated tasks, and the full architectural specifications are not detailed in the text.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47402)

### [RESEARCH CLAIM] Dory2.0 4B: A Looped Language Model That Teaches Itself
_Comes from the authors' own paper or code; not independently verified._

Dory2.0 is a 4B-parameter looped language model whose accuracy increases with the number of loops per token. Across 13 benchmarks, increasing the loop count from one to four raises the model's average score from 43.3 to 58.6. The creators released the model weights in BF16, NVFP4, and GGUF formats.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose the specific training data used, the exact computing resources required for training, or any independent third-party evaluations of the model.
**Sources:**
- [arXiv cs.CL (research)](https://arxiv.org/abs/2612.47240)

### [RESEARCH CLAIM] Learning the dynamics of clinical trajectories during hospitalization
_Comes from the authors' own paper or code; not independently verified._

The authors introduce LYNIC, a medical world model designed to learn the dynamics of inpatient clinical trajectories. LYNIC was pretrained on 2.09 million stays from 1.49 million patients using a corpus of 506.4 million clinical events. The model was evaluated across 606 prediction and retrieval tasks spanning 10 clinical task families and involving 37,074 patients.

**Why it matters:** LYNIC is pretrained on 2.09 million stays and evaluated across 606 prediction and retrieval tasks spanning 10 clinical task families.
**What is still unknown:** The text does not disclose specific performance metrics, exact names of the hospital cohorts, or details about potential clinical deployment limitations.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47620)

### [RESEARCH CLAIM] Placement, Not Variance: Redefining the Axis of Security for Multi-Agent AI Systems
_Comes from the authors' own paper or code; not independently verified._

The location of a highly susceptible agent relative to the graph's Perron eigenvector dictates the direction and magnitude of the threshold shift. At a fixed mean resistance, changing agent placement impacts the epidemic threshold up to four times more than changing variance. Variance is a near-null predictor of cascade size in the live cell regime, whereas placement-aware spectral exposure predicts it well. Placement-aware monitoring reduces the cascade-miss rate at every tested budget.

**Why it matters:** Placement-aware monitoring lowers the cascade-miss rate at every budget tested under a fixed evaluation budget.
**What is still unknown:** The specific details of the deployed multi-agent AI system architecture, the exact algorithms used for guard selection, and broader real-world deployment metrics outside the described theoretical and diagnostic tests are not disclosed in the text.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47747)

### [RESEARCH CLAIM] An engine that derives its own scientific questions
_Comes from the authors' own paper or code; not independently verified._

An engine can derive its next question from equations without relying on training data or a language model. When the square-root law of the amplitude failed for stripe patterns, the engine was led to a sixth-root law. The full equations confirmed all 1,804 forecasts made by the engine on pattern survival.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not disclose the specific architecture, underlying codebase, creators, or broader operational context of the engine.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47516)

### [RESEARCH CLAIM] Machine Studying
_Comes from the authors' own paper or code; not independently verified._

Machine Studying is introduced as a problem where an AI agent prepares for a novel domain using a raw corpus for open-book testing. StudyBench was built as an open-book benchmark across seven code repositories using three sources of asymmetry. Comparing different studying approaches showed that practice provides the clearest improvement in expertise. Because all tested methods remain far below the benchmark ceiling, Machine Studying continues to be an open problem.

**Why it matters:** Not stated in source.
**What is still unknown:** The text does not specify the exact nature of the three sources of asymmetry or the details of how the AI agent is tested open-book.
**Sources:**
- [arXiv cs.AI (research)](https://arxiv.org/abs/2612.47254)

## 3. Not Confirmed Yet & Disputed

### [NOT CONFIRMED YET] Anthropic Claude Desktop Privacy Class Action Complaint
_Several sources found, but no key claim was backed by two of them._
_Note: Only partial article text was available for this story._

A privacy class action complaint titled Boswell v. Anthropic, PBC was filed against Anthropic in N.D. Cal. The 56-page filing is registered as case number 3:26-cv-17205. No findings have been made and no class has been certified yet, as the document currently contains only allegations.

**Why it matters:** Not stated in source.
**What is still unknown:** The specific factual allegations, legal arguments, and details regarding the privacy violations claimed in the complaint are not disclosed in the text.
**Sources:**
- [hallattorneys.com (via Hacker News) (community)](https://hallattorneys.com/dockets/anthropic)
- [CNBC Technology (news)](https://cnbc.com/2026/12/30/anthropic-claude-privacy-backlash.html)

## 4. Also Seen

- [LLM Agents Recover from Silent Tool Failures When Told or When They Know Better](https://arxiv.org/abs/2612.47719) — arXiv cs.CL (1 source(s))
- [Pedagogical RL: Teaching Models to Teach Themselves with Privileged Information](https://arxiv.org/abs/2612.47284) — arXiv cs.LG (1 source(s))
- [How Much Speedup Is Left for Speculative Decoding on MoE Models?](https://arxiv.org/abs/2612.47734) — arXiv cs.AI (1 source(s))
- [DecoDLM: Decoupled Representations and Minimax Scheduling for Continuous Diffusion Language Models](https://arxiv.org/abs/2612.47820) — arXiv cs.CL (1 source(s))
- [Causal Mask in One Neuron](https://arxiv.org/abs/2612.47381) — arXiv cs.CL (1 source(s))
- [Bayesian Optimization for Full Scaling Analysis of Foundation Models](https://arxiv.org/abs/2612.47552) — arXiv cs.LG (1 source(s))
- [Looped-RSI: When the Consolidated Whole is Greater Than The Sum of Its parts](https://arxiv.org/abs/2612.47265) — arXiv cs.AI (1 source(s))
- [When to Skip the Target in LLM Agents: Reversibility-Aware Speculative Cascade for Tool Execution](https://arxiv.org/abs/2612.47899) — arXiv cs.CL (1 source(s))
- [Where Multilingual Rule Portability Fractures: Which Directives Survive Translation and Which Stop Binding?](https://arxiv.org/abs/2612.47707) — arXiv cs.CL (1 source(s))
- [Enabling LLM-Guided Algorithm Development in a Production MIP Solver](https://arxiv.org/abs/2612.47670) — arXiv cs.AI (1 source(s))
- [Impossible Requests: Eliciting Library Hallucinations in Python Code](https://arxiv.org/abs/2612.47694) — arXiv cs.CL (1 source(s))
- [Answer Every Label at Once: One-Pass Multi-Label Classification with a Pre-Filled Answer Sheet](https://arxiv.org/abs/2612.47496) — arXiv cs.CL (1 source(s))
- [Foresighter: Thinking Beyond the Next Token](https://arxiv.org/abs/2612.47510) — arXiv cs.LG (1 source(s))
- [Disagreement Is Enough: Training Cascade Routers Without Labels or Frontier Calls](https://arxiv.org/abs/2612.47695) — arXiv cs.AI (1 source(s))
- [Bypass, Dampen, or Amplify: The Turn-Start Reset for Mechanistic Control of Interrupted Generation](https://arxiv.org/abs/2612.47611) — arXiv cs.AI (1 source(s))
- [Benchmarks, Skills and Workflows: Agentic AI for Materials Simulations](https://arxiv.org/abs/2612.47202) — arXiv cs.AI (1 source(s))
- [SUTRA: Sound Upstream Trajectories Reinforce Accuracy](https://arxiv.org/abs/2612.47325) — arXiv cs.LG (1 source(s))
- [SQLAct: SQL as the Action Space for Web Agents](https://arxiv.org/abs/2612.47759) — arXiv cs.AI (1 source(s))
- [SingVL-S1: Unified Multimodal Decision Models with Efficient Shared-Prefix Parallel Inference](https://arxiv.org/abs/2612.47735) — arXiv cs.AI (1 source(s))
- [LLM Extractor Errors Are Not Random: Protagonist Bias in Knowledge Graph Extraction](https://arxiv.org/abs/2612.47326) — arXiv cs.CL (1 source(s))
- [DECAF: Cost-based Dynamic Agentic Planning under Budget Constraints](https://arxiv.org/abs/2612.47551) — arXiv cs.CL (1 source(s))
- [Recovering Pruned MoEs by Adapting Expert Outputs](https://arxiv.org/abs/2612.47585) — arXiv cs.LG (1 source(s))
- [Updated Facts Answer the Wrong Questions: Knowledge Editing Across Text and Speech](https://arxiv.org/abs/2612.47343) — arXiv cs.CL (1 source(s))
- [Enhancing Trustworthiness of Fine-Tuned LLMs via Regularized Subset Selection](https://arxiv.org/abs/2612.47773) — arXiv cs.CL (1 source(s))
- [Preserving Action Supervision in Long Agent Trajectories with Summary--Witness Compression](https://arxiv.org/abs/2612.47560) — arXiv cs.AI (1 source(s))
- [Don't Forget Where to Unmask: Continual Learning for Diffusion Language Models via Corrective Selector Imitation](https://arxiv.org/abs/2612.47477) — arXiv cs.LG (1 source(s))
- [BrowSA: Semantic Aware Sparse Attention for Web Agents with KV cache packing](https://arxiv.org/abs/2612.47797) — arXiv cs.CL (1 source(s))
- [Less Is More: Grounding Patient Simulators in Real Conversations](https://arxiv.org/abs/2612.47347) — arXiv cs.CL (1 source(s))
- [CausalMix: Benchmarking Hybrid Causal Discovery with Language Models](https://arxiv.org/abs/2612.47348) — arXiv cs.AI (1 source(s))
- [Neural Transition Stitching: Offline RL without Deep Value Functions](https://arxiv.org/abs/2612.47550) — arXiv cs.LG (1 source(s))
- [HiBlock: Learning Hierarchical Block-Size Policy for Cross-Domain Generalisation in Diffusion Large Language Models](https://arxiv.org/abs/2612.47860) — arXiv cs.CL (1 source(s))
- [Sketched Influence Is Damped Influence Plus Sketch Noise: What Averaging Projections Can and Cannot Fix](https://arxiv.org/abs/2612.47336) — arXiv cs.LG (1 source(s))
- [Pre-generation Readout of Retrieved Answer Content in Decoder-Only Language Models](https://arxiv.org/abs/2612.47696) — arXiv cs.CL (1 source(s))
- [TraceVista: Understanding Agent Trajectories through Hierarchical Cognitive Compression](https://arxiv.org/abs/2612.47526) — arXiv cs.AI (1 source(s))
- [Rotary Transformers Recognize No New Regular Languages](https://arxiv.org/abs/2612.47198) — arXiv cs.LG (1 source(s))
- [Executable guideline graphs improve large language model decision making in acute myeloid leukaemia](https://arxiv.org/abs/2612.47207) — arXiv cs.AI (1 source(s))
- [SeamForge: Closing the Formal-to-Physical Seam via Automated Dimensional-Nullspace Obstruction Synthesis, Symmetry-Breaking Retraction, and Anti-Gaming Verification](https://arxiv.org/abs/2612.47360) — arXiv cs.LG (1 source(s))
- [Semantic-Agent: A Framework for Ontology Engineering with LLM-based Agents](https://arxiv.org/abs/2612.47277) — arXiv cs.AI (1 source(s))
- [ATLAS - Actionable Topic Learning At Scale: Distilling LLM Expertise into Actionable Insights](https://arxiv.org/abs/2612.47363) — arXiv cs.CL (1 source(s))
- [From $\mathcal{A}$ to $(\mathcal{A} \mid \boldsymbol{s})$: State-Conditioned Optimization Algorithm Design with Large Language Models](https://arxiv.org/abs/2612.47763) — arXiv cs.AI (1 source(s))
- [Revisiting Cross-Lingual Alignment in the Era of Multilingual LLM Embeddings](https://arxiv.org/abs/2612.47643) — arXiv cs.CL (1 source(s))
- [Hardness Is Not Enough: What Contrastive Error Audits Identify](https://arxiv.org/abs/2612.47423) — arXiv cs.LG (1 source(s))
- [A Mathematical Theory of AI Flow for Communication](https://arxiv.org/abs/2612.47569) — arXiv cs.AI (1 source(s))
- [T-Audio: An Audio Large Language Model with Enhanced Tool Use](https://arxiv.org/abs/2612.47781) — arXiv cs.CL (1 source(s))
- [Lost in Discretization: Which Conservation Laws Survive Gradient Steps?](https://arxiv.org/abs/2612.47272) — arXiv cs.LG (1 source(s))
- [Neither Prefixes nor Expansions: Learning and Mixing Sparse Representations of Text Embeddings](https://arxiv.org/abs/2612.47407) — arXiv cs.CL (1 source(s))
- [NormGenesis-Harness: What Execution Harnesses Do Multilingual Social-Norm Synthesis, Violation Recovery, and Adaptive Agents Require?](https://arxiv.org/abs/2612.47898) — arXiv cs.CL (1 source(s))
- [QuRepair: Diagnosis-Guided LLM Repair for Multi-Framework Quantum Software](https://arxiv.org/abs/2612.47351) — arXiv cs.AI (1 source(s))
- [CanonSpan: Diagnosing Silent Span Failures under Unicode Equivalence](https://arxiv.org/abs/2612.47637) — arXiv cs.CL (1 source(s))
- [Search, Then Race: A Simulation-Optimization Approach to Hyperparameter Tuning under Evaluation Noise](https://arxiv.org/abs/2612.47502) — arXiv cs.LG (1 source(s))
- [A Paraconsistent Logic of Contexts for Feed-forward Neural Networks: a Kochen-Specker Analogue of Layerwise Representation and Reconciliation](https://arxiv.org/abs/2612.47385) — arXiv cs.LG (1 source(s))
- [EchoVerse: Learning a Probabilistic Volume-Time Analog for Echocardiographic Ejection Fraction](https://arxiv.org/abs/2612.47216) — arXiv cs.LG (1 source(s))
- [xSleep-RAG: Retrieval-Augmented Generation for Explainable Sleep Foundation Models](https://arxiv.org/abs/2612.47513) — arXiv cs.CL (1 source(s))
- [What Layer Imbalances Guarantee in Deep Linear Networks](https://arxiv.org/abs/2612.47420) — arXiv cs.LG (1 source(s))
- [Where Does Neural Ocean Emulator Error Live? A Depth-Resolved Decomposition](https://arxiv.org/abs/2612.47530) — arXiv cs.LG (1 source(s))
- [GeoModRank: A Controlled Study of Self-Supervised Spatial Embeddings for Multimodal Geospatial Interpolation](https://arxiv.org/abs/2612.47387) — arXiv cs.LG (1 source(s))
- [Transformer Accelerated Smoothed Particle Hydrodynamics for Friction Extrusion](https://arxiv.org/abs/2612.47489) — arXiv cs.LG (1 source(s))
- [AI4Plasma IV: Surrogate-Assisted Multiobjective Optimization of Capacitively Coupled Plasma Processing](https://arxiv.org/abs/2612.47605) — arXiv cs.LG (1 source(s))
- [CrashBoxNet and CrashBoxSim: A Neural Full-Field Surrogate and an Open Dataset for Progressive Crushing](https://arxiv.org/abs/2612.47239) — arXiv cs.LG (1 source(s))
- [Contextual Probability from Semantic Minimality: Exact Information Costs in Decision Making](https://arxiv.org/abs/2612.47203) — arXiv cs.AI (1 source(s))
- [Anthropic replaced the spyware Umber Finch with another: Glistening Summit](https://reddit.com/r/Anthropic/comments/1yxbzbi/they_just_replaced_the_spyware_with_another) — reddit.com (via Hacker News) (1 source(s))
- [Black Box: The Chatbots | Life Raft | Ep 4 – podcast](https://theguardian.com/news/audio/2026/dec/31/black-box-the-chatbots-life-raft-podcast) — The Guardian AI (1 source(s))
- [An Improved Nutcracker Optimization Algorithm with Competitive and Cooperative Strategies for Constrained Optimization Problems](https://arxiv.org/abs/2612.47599) — arXiv cs.AI (1 source(s))
- [Request Your Claude Data](https://declauding.org/) — declauding.org (via Hacker News) (1 source(s))
- [Best of 2026: Michael Pollan on why AI will never be conscious – podcast](https://theguardian.com/science/audio/2026/dec/31/best-of-2026-michael-pollan-why-ai-will-never-be-conscious-podcast) — The Guardian AI (1 source(s))
- [AI doesn’t scare me. Why? Because humans will always want more | Naomi Alderman](https://theguardian.com/commentisfree/2026/dec/31/ai-humans-want-more-rapid-technology) — The Guardian AI (1 source(s))
- [‘Our deep soul need for intimacy gets buried by AI rubble’: Andrew Garfield on cults, daddies and doomsday](https://theguardian.com/film/2026/dec/31/andrew-garfield-simon-rich-artificial-interview-ai-sam-altman) — The Guardian AI (1 source(s))

## 5. Run Details

- Sources checked: 32
- Stories found (after dedup/grouping): 82
- Rejected by filter: 0
- Main stories with a second independent source: 1 of 15
- Restored by second look: 0
- API calls per model: `gemini-3.5-flash-lite`: 16, `gemini-3.8-flash`: 7, `gemini-4-hydrogen`: 2, `gemini-decision-2`: 2, `gemini-helium`: 2
- Critic: Critic flagged 6 issue(s); regenerated once.
- Quota fallback: Role 'crosscheck': primary model 'gemini-4-hydrogen' was not responding; switched to fallback 'gemini-3.8-flash'.
- Quota fallback: Role 'critic': primary model 'gemini-3.8-flash' was not responding; switched to fallback 'gemini-3.5-flash-lite'.
- Errors:
  - Search for second sources had problems: ReadTimeout: The read operation timed out
