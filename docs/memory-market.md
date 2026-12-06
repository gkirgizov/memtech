# Agent memory market: how vendors plug in, sell, and to whom

*As of 2026-10-03. Companion to `rival-systems.md` (accuracy) and `memory-inspection.md` (inspection). Five research helpers read pricing pages, docs, repos, funding posts and surveys. Stars, downloads, Mem0's funding post, AgentCore pricing, Anthropic's memory customers and the Stack Overflow survey were re-checked directly. Prices are list prices on this date.*

Memory is sold three ways:
- **Standalone services:** Mem0, Zep, Supermemory, Hindsight, Honcho, Cognee.
- **Inside a framework or agent runtime:** Mastra, LangChain, Letta.
- **Inside a cloud or model platform:** AWS, Google, Microsoft and Anthropic. In China: Alibaba, ByteDance, Tencent and Zhipu.

The platforms have made basic fact memory cheap. It costs storage plus extraction tokens, or nothing beyond model tokens. Standalone vendors survive on three things: distribution through framework and coding-agent plugins, enterprise compliance packages, and benchmark marketing. Willingness to pay is thin:
- The only revenue figure for any vendor is Zep's ARR "nearing $1 million". It comes from a gated S&P Global report and was not re-checked.
- 4.0% of agent builders use mem0, against 42.9% using Redis.
- No memory vendor has a Series B.

## Priorities

| Tier | Who | Why it matters | User base (our estimate) |
|---|---|---|---|
| **1: sets the market** | Mem0 | the default library: most adoption, the AWS Strands deal, $24M | 10^5 developers, 10^2–10^3 paying |
| | AWS AgentCore Memory | generally available and priced; the default for AWS agent builders | not disclosed; 10^2–10^3 accounts |
| | Anthropic (memory tool, Managed Agents memory stores) | the only named large-enterprise memory results (Rakuten, Wisedocs, Netflix); the agent edits files | follows Claude API usage |
| | Hindsight (Vectorize) | fastest 2026 momentum, the most benchmark marketing, the best inspection UI | 10^4 developers, 10^1–10^2 paying; 8 staff |
| | Zep / Graphiti | the enterprise compliance package and the temporal-graph pattern; named enterprise logos | 10^2 paying (≈ $1M ARR at $125–375/month) |
| | Framework memory (Mastra, LangChain) | a free substitute bundled where developers already are | Mastra memory 3.7M npm downloads/month |
| **2: credible, niche or regional** | Supermemory, Honcho, Cognee, Google Memory Bank, Microsoft Foundry memory, MemTensor (MemOS), ByteDance (OpenViking / Viking Memory), Tencent, Letta, Redis | see the matrices | 10^3–10^4 developers each, 10^1–10^2 paying |
| **3: minor or fading** | Memori, EverMind (EverOS), MemMachine, mem9, ByteRover, Backboard, Memobase (dormant), LangMem (stalled since Oct 2025) | | ≤ 10^3 developers, ≤ 10^1 paying |

Tiering criteria: funding, adoption, enterprise footprint, 2026 momentum and platform partnerships. The estimates are order-of-magnitude inferences from downloads, prices and claimed counts, not sourced numbers. OpenAI sells no developer memory. Its consumer memory, at ChatGPT scale, sets what users expect.

## Scale

| Vendor | GitHub stars | Downloads / 30 days | Funding | Staff | Claimed |
|---|---|---|---|---|---|
| Mem0 | 66.5k | 2.0M PyPI + 0.56M npm | $24M seed + A (Kindred; Basis Set), Oct 2025 | 10 (YC) – 27 (LinkedIn) | 186M API calls in Q3 2025, up from 35M in Q1; "150,000+ developers" |
| Hindsight | 45.0k (in 11 months) | 0.93M PyPI + 0.16M npm | $3.6M seed (True Ventures, 2024) | 8 | unnamed "Fortune 500 enterprises" |
| OpenViking | 39.2k | — | ByteDance | — | — |
| Zep / Graphiti | 31.4k (Graphiti) | zep-cloud 0.26M PyPI + 0.47M npm; graphiti-core 0.61M PyPI | YC W24; later rounds not found | 10 | 1.4M active graphs |
| Cognee | 31.3k | 88k PyPI | $1.5M + $7.5M seed (Pebblebed, Feb 2026) | — | "70+ companies" |
| Supermemory | 31.1k | 0.10M PyPI + 0.46M npm | $3M seed (Oct 2025) | 14 | "100k+ organizations"; "1T+" vs "100B+" tokens/month on two pages |
| Mastra | 28.5k (framework) | @mastra/memory 3.7M npm | $13M seed + $22M A (Spark, Apr 2026) | 45 | — |
| Tencent Agent Memory | 27.7k (since Apr 2026) | — | Tencent | — | — |
| Letta | 25.0k | client 0.13M PyPI + 0.45M npm; letta-code 0.46M npm | $10M seed (Felicis, 2024) | 17 | Bilt runs 1M+ agents |
| Memori | 17.1k | 19k PyPI | not found | 17 | — |
| EverOS | 13.3k | 21k PyPI | Shanda-incubated | — | — |
| MemOS | 11.7k | 1.5k PyPI | ≥ ¥100M Pre-A (Huawei Hubble, Honor, SenseTime), Jul 2026, plus Pre-A+ (secondary) | — | "500+ enterprises", 50M calls/month (secondary) |
| Honcho | 7.4k | 0.53M PyPI + 0.18M npm | $5.35M pre-seed (2025) + $13.3M (Form D, Jun 2026) | 6–15 | — |
| LangMem | 1.7k | 0.70M PyPI | LangChain | — | — |

- **Most download volume comes from coding-agent harnesses.** Memory plugins compete for slots in OpenClaw (391k stars) and Hermes (251k). Hindsight and Honcho downloads track those harnesses, not paying customers.
- **Monthly downloads swing about 2× month to month.** Hindsight went 0.54M (May), 1.93M (Aug), 0.92M (Sep).

## How they plug in

| System | Integration pattern | Surfaces | Distribution | Self-host | Compliance |
|---|---|---|---|---|---|
| Mem0 | add/search; OpenAI-compatible proxy; background "Dream" consolidation | REST, Python/TS, hosted MCP, CLI, dashboard | Strands MemoryStore ("exclusive memory provider" per Mem0; AWS says "strategic partnership"); providers in ADK and MS Agent Framework; native in CrewAI, Flowise, Langflow; n8n, Zapier; coding-agent plugins | Apache-2.0. Graph, decay and Dream are Platform-only since v3 | SOC 2 Type I, "HIPAA ready" |
| Zep | messages in; an assembled context block out; `graph.add` for business data | REST, Python/TS/Go, hosted MCP through your identity provider, CLI | ~15 frameworks incl. ADK, Strands, MS Agent Framework, NeMo | no; Community Edition dropped Apr 2025. Graphiti Apache-2.0; BYOC | SOC 2 Type II, HIPAA BAA, BYOK, attribute-based access, legal hold, SLA |
| Hindsight | retain / recall / reflect, as API or MCP tools; background consolidation | REST, Python/TS/Go, MCP, CLI, web UI | 50+ integrations incl. AgentCore, ADK, Dify, n8n; OpenClaw and Hermes plugins | the whole engine, MIT; BYOC and on-prem | SOC 2 Type II, SSO, audit logs, 99.9% SLA |
| Supermemory | add/search/profile; a `withSupermemory` wrapper injects and saves automatically; a filesystem tool; live connectors (Drive, Gmail, Notion, GitHub) | REST, TS/Python, hosted MCP, CLI, console | coding-agent plugins, Vercel AI SDK, OpenAI Agents SDK | a free binary; the engine is closed | SOC 2 Type II, HIPAA BAA from Scale |
| Honcho | messages per "peer"; background reasoning; `context()` injection; `.chat()` answers | REST, Python/TS, MCP, CLI | built into Hermes; coding-agent plugins | AGPL-3.0 server; the fine-tuned models are cloud-only | SOC 2 Type I badge |
| Cognee | remember / recall / improve / forget into a graph plus vectors | REST, Python/TS/Rust, local MCP, UI | 35 integrations incl. Strands, Claude Agent SDK; Slack/GitHub/Drive connectors | Apache-2.0; BYOC engagements | GDPR, RBAC |
| Mastra | automatic inside the framework (Observational Memory); a Memory Gateway proxy for any framework | TS framework; OpenAI/Anthropic-compatible gateway | its own framework; any other by URL change | Apache-2.0 plus source-available enterprise code | SOC 2 Type II, BAA |
| Letta | the agent owns its memory as git-backed Markdown; no memory API | TS SDK, hosted MCP, CLI, desktop | coding agents via MCP; Slack, Discord | Apache-2.0; sharing and vector search are cloud-only | SSO, RBAC on Enterprise |
| AWS AgentCore | events in; LLM strategies (semantic, preference, summary, episodic) write records; a self-managed strategy hands extraction to your pipeline | AWS API and SDKs; namespaces | Strands, LangGraph, CrewAI; Mem0 + Neptune reference build | AWS only | IAM, KMS, VPC; AWS certifications |
| Google Memory Bank | events in; Gemini extracts facts into topics; profiles trace each field to its conversation | Agent Platform API; ADK's pluggable `BaseMemoryService` (Mem0 ships one) | ADK, LangGraph, CrewAI | GCP only | IAM conditions per scope, CMEK, VPC-SC, HIPAA, residency |
| Microsoft Foundry | extraction of profile, summary and procedural memory; a memory search tool | Foundry APIs; Agent Framework context providers (Mem0, Redis, Neo4j, Cosmos DB) | Agent Framework | Azure only; preview, no VNet | Azure |
| Anthropic | memory as files Claude edits: the memory tool on your storage, or hosted stores mounted at `/mnt/memory` | Messages API tool; Managed Agents API; Console | Claude on its API, Bedrock and Vertex | the memory tool runs on your storage | a version per write, attributed to the session; redaction |
| MemOS | add/search; a "MemCube" memory OS; a scheduler | REST, Python, MCP, plugins | OpenClaw, Hermes, Coze, Dify | Apache-2.0; private deployment | none named |
| OpenViking | a `viking://` filesystem with tiered summaries | HTTP, Python/Go/TS, CLI, MCP | Claude Code, Codex, Cursor, TRAE, OpenClaw | AGPL-3.0; the SaaS is pinned to Doubao models | none named |

Five ways in, from oldest to newest:
- **An explicit add/search API.** Every service has one; it is table stakes.
- **Transparent capture.** A proxy or client wrapper records and injects memory without code changes: Mem0's proxy, Supermemory's wrapper, Mastra's Gateway, Memori's client wrapper.
- **Memory as files the agent edits.** Anthropic's tool and stores, Letta MemFS, LangChain Deep Agents, OpenAI Agents SDK sandbox memory, Supermemory's filesystem tool. This is the 2026 direction: the harness owns memory, and the store is a directory.
- **Harness plugins and hosted MCP.** Every startup ships plugins for Claude Code, Cursor, Codex, OpenClaw and Hermes. This is now the main acquisition channel.
- **Platform slots.** AgentCore's self-managed strategy, ADK's `BaseMemoryService`, MS Agent Framework context providers and the Strands `MemoryStore` are where a third-party memory enters a cloud. Mem0 occupies most of them.

## How they sell

| System | Model and price | Sells to | Named deployments |
|---|---|---|---|
| Mem0 | open core. Hobby free (10K adds, 1K retrievals/month); Starter $19; Pro $249 (500K adds, 50K retrievals, graph); Enterprise | developers first, "side projects" to "compliance & SLAs" | OpenNote, RevisionDojo (tutoring). The logo strip (AWS, NVIDIA, Samsung) is captioned "developers build with", not customers |
| Zep | closed SaaS on credits (1 credit = one message ≤ 350 bytes). Free 10K; Flex $125 (50K); Flex Plus $375 (200K); retrieval free; $13K first-year program for startups that raised $1–10M | enterprises, demo-first; "context layer for enterprise data" | Samsung, Zscaler, Twin Health, HoneyBook |
| Hindsight | free MIT engine plus usage-billed cloud: retain $10/M tokens, recall $0.75/M, reflect $0.05/call, storage $0.25/M tokens/month | agent builders, coding-agent users | none named |
| Supermemory | credits on subscription floors: Free, Pro $19, Max $100, Scale $399; memory $5/M tokens, search $5/M queries | developers and coding-agent users; consumer apps shut 2026-09-09 | Adapta, Chatarmin, Scira (switched from Mem0) |
| Honcho | AGPL server plus usage cloud: ingest $2/M tokens, `context()` free, `.chat()` $0.001–0.50 per query | developers; companions, coding, NPCs | Hermes (bundled); no case studies |
| Cognee | open core at $1/M tokens; fixed-scope BYOC engagements | teams and enterprises ("company brain") | Bayer, University of Wyoming, Knowunity, a tier-1 bank |
| Mastra | memory free in the framework; Gateway $10/M memory tokens plus model tokens at market + 5.5% | TypeScript developers, regulated enterprises | Brex, Indeed, Marsh McLennan (framework customers) |
| Letta | runtime: Free (3 agents), Pro $20/month, API $20 + $0.10 per active agent | prosumers and developers; now coding agents | Bilt (1M+ agents), 11x, Kognitos (all before the March 2026 pivot) |
| AWS AgentCore | $0.75 per 1K long-term records/month ($0.25 self-managed), $0.50 per 1K retrievals; short-term $0.25 per 1K events, then $1/GB from 2026-10-06 | AWS agent builders | S&P Global Market Intelligence (episodic memory) |
| Google Memory Bank | $0.30/GiB-month, $0.085 per 3M reads, $0.085 per 1M writes, plus Gemini tokens | GCP and ADK builders | none named |
| Microsoft Foundry | model tokens only (preview) | Azure builders | none named |
| Anthropic | tokens; Managed Agents $0.08/session-hour | Claude API enterprises | Rakuten (97% fewer first-pass errors), Wisedocs (30% faster), Netflix |
| MemOS | paid tiers listed at $19 and $286, shown as $0; private deployment | Chinese enterprises, device makers | Haier, Lenovo, Anker (secondary) |
| Memori | Team from $60K/year, Business from $150K/year | enterprises | SK Networks; MongoDB partnership |

- **Open core is the default.**
  - The engine is free: Hindsight's under MIT, Honcho's under AGPL, Cognee's and Mem0's under Apache-2.0.
  - What is sold is the hosted cloud, enterprise compliance, BYOC, and features held back from open source. Mem0 moved graph memory, decay and Dream to the Platform. Honcho keeps its fine-tuned models cloud-only.
  - Zep went the other way and closed self-hosting.
- **No two vendors meter the same thing.** Units include adds and retrievals, 350-byte credits, tokens, agents, records, GiB, and model tokens only. Prices churn:
  - Zep changed its plans four times in 18 months, Letta four, Cognee three, and Mem0 and Honcho twice each.
  - Subsidies are everywhere: MemOS tiers shown at "$0", EverOS Pro "free during beta", startup credits of $1K–15K.
- **Every vendor markets a benchmark win, and none of them can be compared.** LoCoMo claims run 80–96% under each vendor's own judge. Supermemory's 97% is a retrieval recall. The platforms publish none.
- **China treats memory as a loss leader.**
  - Alibaba stores memory for free.
  - ByteDance pins OpenViking's SaaS to Doubao models.
  - Tencent's plugin defaults to its own model endpoint and vector DB.
  - Startups earn through private deployment for device makers and through strategic capital. No vendor page names a compliance certificate.

## Who buys, for what

- **Every vendor markets the same list:** support, healthcare, education, sales/CRM, companions and coding agents.
- **Named deployments rank differently:**
  - personal assistants and productivity (7 named) and enterprise workflow (7, four of them through Anthropic);
  - education (4–5) and sales or recruiting (3–5);
  - health and wellness (2–4), then customer support (1) and companions (1).
- **Coding agents are where usage is, but not where money is.** Individual developers on OpenClaw, Hermes and Letta Code drive most downloads and few contracts.
- **Two buying motions.**
  - Developer self-serve: Mem0, Supermemory, Hindsight and Honcho lead with $0–19 tiers and plugins.
  - Enterprise demo-first: Zep, Memori at $60K+, Cognee BYOC.
  - Platforms win the enterprise default because compliance, IAM and residency come with the cloud.
- **Surveys find memory demand without memory products.**
  - In Stack Overflow 2025's 3,398 agent builders: Redis 42.9%, Supabase 20.9%, ChromaDB 19.7%, pgvector 17.9%. Dedicated products: LangMem 4.8%, mem0 4.0%, Zep 2.8%, Letta 2.5%.
  - 451 Research finds memory is the capability enterprises most expect from agents (46.9%), and calls the market around it "strikingly small" (via Zep's reprint, not re-checked).
- **The 2025–26 retreats:** Zep closed self-hosting, Letta pivoted to coding agents, Supermemory shut its consumer apps, Memobase went dormant, LangMem stalled, and Meta bought Limitless.

## What a chat turn costs

The unit: one turn writes one 500-token exchange and makes one retrieval of about 1k tokens. Prices are self-serve list prices. The arithmetic is ours.

| System | ≈ $ per turn | Notes |
|---|---|---|
| Cognee | 0.0005 | $1/M tokens; retrieval included |
| Honcho | 0.001 | ingest $2/M; `context()` free |
| AWS AgentCore | 0.0015 (first month) | event $0.00025 + retrieval $0.0005 + a record at $0.00075 per month, accumulating |
| **ours (cost, not price)** | **0.0017** | write ≈ $0.0001 + read $0.0016 at 1M tokens of history; the read grows with history (≈ $0.003 at 10M, on the one conversation measured) |
| Supermemory | 0.0025 | memory $5/M tokens; search $5/M queries |
| Mem0 | 0.004–0.005 | Starter or Pro; the retrieval quota binds first |
| Mastra Gateway | 0.005 | $10/M memory tokens, plus model markup |
| Hindsight | 0.006 | retain $10/M + recall $0.75/M; storage extra |
| Zep | 0.015 | ≈ 6 credits per 2 KB exchange; retrieval free |
| Google Memory Bank | ≈ extraction tokens | storage and reads are near zero |
| Anthropic memory tool | tokens only | the agent's own reads and writes |

Our cost profile is the inverse of the market's. Vendors spend LLM calls at write time and make reads an index lookup. We write cheaply and pay the filter on every read. Per turn we land inside the market band at cost, but our read grows with history while theirs does not.

## What this means for us

- **Basic memory is commoditized.** Fact extraction, consolidation and vector recall now come with every cloud at storage-plus-token prices.
- **The platforms leave four things open.** None has graph or temporal structure, provenance a person can follow, an inspection UI with an audit trail, or published evaluations. Our design is strongest on the first, second and fourth.
- **The way in is a slot, not a sales team.** A new memory enters through the platform slots, the coding-agent harness plugins and MCP. Mem0 holds most platform slots. Hindsight and Honcho won the harness slots by being free and open.
- **A standalone memory company is a hard business on this evidence.** The best-documented vendor has about $1M ARR, and enterprises buy memory from their cloud or model provider. Our position: the filter, as a cheap calibrated scorer over readable items, is worth more as infrastructure that a platform or harness plugs in than as one more memory API. That is a judgement, not a finding.

## Sources

Vendors
- Mem0 — https://mem0.ai/pricing ; https://mem0.ai/series-a ; https://docs.mem0.ai/platform/platform-vs-oss ; https://mem0.ai/blog/aws-and-mem0-partner-to-bring-persistent-memory-to-next-gen-ai-agents-with-strands
- Zep — https://www.getzep.com/pricing ; https://www.getzep.com/emerging ; https://www.getzep.com/blog/announcing-a-new-direction-for-zeps-open-source-strategy/ ; https://www.getzep.com/analysts/sp-market-intelligence-report/ (gated)
- Supermemory — https://supermemory.ai/pricing ; https://supermemory.ai/blog/an-update-to-supermemory ; https://supermemory.ai/blog/supermemory-raises-3-million-and-building-the-best-memory-engine-for-llms
- Hindsight — https://vectorize.io/pricing ; https://hindsight.vectorize.io/integrations ; https://vectorize.io/startups
- Honcho — https://honcho.dev ; https://www.sec.gov/Archives/edgar/data/2140612/000214061226000001/primary_doc.xml
- Cognee — https://www.cognee.ai/pricing ; https://www.cognee.ai/customers
- Mastra — https://mastra.ai/pricing ; https://gateway.mastra.ai/docs/features ; https://mastra.ai/blog/series-a
- Letta — https://docs.letta.com/pricing/index.md ; https://www.letta.com/blog/our-next-phase ; https://www.letta.com/case-studies/bilt/
- LangChain — https://www.langchain.com/blog/your-harness-your-memory ; https://docs.langchain.com/oss/python/deepagents/memory
- MemOS — https://memos.openmem.net/en/pricing ; funding https://m.chinaventure.com.cn/news/113-20260720-392362.html
- OpenViking — https://github.com/volcengine/OpenViking ; Viking Memory billing https://docs.byteplus.com/en/docs/VikingDB/Billing_of_VikingMem
- EverOS — https://evermind.ai/everos ; Memori — https://memorilabs.ai/pricing/ ; MemMachine — https://memmachine.ai/pricing ; mem9 — https://mem9.ai/pricing/ ; Tencent — https://github.com/TencentCloud/TencentDB-Agent-Memory ; Alibaba — https://help.aliyun.com/zh/model-studio/long-term-memory

Platforms
- AWS AgentCore — https://aws.amazon.com/bedrock/agentcore/pricing/ ; https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory-self-managed-strategies.html
- Google Memory Bank — https://cloud.google.com/vertex-ai/pricing ; https://adk.dev/sessions/memory/
- Microsoft — https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/what-is-memory ; https://learn.microsoft.com/en-us/agent-framework/integrations/by-component/context-providers/
- Anthropic — https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool ; https://platform.claude.com/docs/en/managed-agents/memory ; https://claude.com/blog/claude-managed-agents-memory
- OpenAI — https://developers.openai.com/api/docs/guides/conversation-state ; https://openai.github.io/openai-agents-python/sandbox/memory/
- Redis — https://redis.io/agent-memory/ ; Databricks — https://docs.databricks.com/aws/en/agents/agent-memory/managed-memory

Market
- Stack Overflow Developer Survey 2025, AI agents — https://survey.stackoverflow.co/2025/ai
- Bessemer, State of AI 2025 — https://www.bvp.com/atlas/the-state-of-ai-2025 ; a16z, continual learning — https://a16z.com/why-we-need-continual-learning/ ; Activant, the memory moat — https://www.activantcapital.com/research/the-memory-moat
- Adoption: GitHub API, pypistats.org and api.npmjs.org, read 2026-10-03
