  
**SUMMER 2025**

**Master Plan**

Agentic AI  •  AWS & DevOps  •  Claude Code

| 13 weeks of study | 650+ total hours | 3 skills mastered | 15+ projects built |
| :---: | :---: | :---: | :---: |

June • July • August 2025

Full-time  •  6–8 hours/day  •  Python-first  •  Startup-focused

# **Overview & Philosophy**

This plan gives you a structured, full-time 13-week summer to go from dabbler to genuinely skilled across three of the most in-demand technical areas of 2025\. The order is intentional: each skill builds on the last. You start with Claude (the tool you already have in your hands), move to Agentic AI (the biggest idea in the industry), then finish with AWS (the infrastructure layer that makes everything production-ready).

| The Golden Rule: Learn by building. Every week ends with a mini-project. Every month ends with a capstone. Claude is your co-founder throughout — use it to learn, to build, and to document everything. |
| :---- |

## **Why this order?**

* Claude first — you already have access, it accelerates learning every other skill, and it is the lowest barrier to your first shipped product

* Agentic AI second — this is the conceptual framework that makes AWS and Claude click together into real products

* AWS last — you now have the mental models to understand WHY each AWS service exists, not just what it does

## **Daily Structure (6–8 hours)**

| Time Block | Activity | Tool / Resource | Output |
| :---- | :---- | :---- | :---- |
| 9:00 – 11:00 | Theory & concepts | Claude (learning prompt) | Notes in Claude / Cowork doc |
| 11:00 – 13:00 | Hands-on practice | Claude Code \+ terminal | Working code or project |
| 14:00 – 16:00 | Build the week’s project | Claude Code \+ docs | Committed to GitHub |
| 16:00 – 17:00 | Review & document | Claude Cowork | Running knowledge doc |
| 17:00 – 18:00 | Explore / bonus topics | YouTube, docs, X/Twitter | Saved links, questions for tomorrow |

| Use Claude as your teacher every single day. Paste the learning prompt for each skill. Ask follow-up questions. Ask it to quiz you. Ask it to review your code. Ask it to explain errors. It is free tutoring from a senior engineer, available 24/7. |
| :---- |

# **13-Week Master Timeline**

**JUNE 2026 Month 1: Claude & Claude Code Mastery**

| Week | Dates | Focus | Hours | Milestone |
| :---- | :---- | :---- | :---- | :---- |
| Week 1 | June 2–8 | Prerequisites \+ How Claude works | 42 hrs | First API call in Python |
| Week 2 | June 9–15 | Anthropic API deep dive \+ Streaming | 42 hrs | Streaming chat backend |
| Week 3 | June 16–22 | Prompt engineering \+ Tool use | 42 hrs | Claude tool-use demo app |
| Week 4 | June 23–29 | Hooks \+ Subagents \+ MCP \+ Capstone | 42 hrs | SaaS MVP \+ 2 hooks \+ 2 subagents live |

**JULY — Month 2: Agentic AI Mastery**

| Week | Dates | Focus | Hours | Milestone |
| :---- | :---- | :---- | :---- | :---- |
| Week 5 | June 30–July 6 | Agent fundamentals \+ ReAct loop | 42 hrs | First working ReAct agent |
| Week 6 | July 7–13 | Tool use \+ Memory systems | 42 hrs | Agent with persistent memory |
| Week 7 | July 14–20 | RAG \+ Multi-agent systems | 42 hrs | RAG-powered knowledge agent |
| Week 8 | July 21–27 | Orchestration \+ LangGraph/CrewAI | 42 hrs | Multi-agent research system |
| Week 9 | July 28–Aug 3 | Advanced agents \+ Capstone | 42 hrs | Deployed agentic SaaS product |

**AUGUST — Month 3: Deploy, Measure, Launch**

| Week | Dates | Focus | Hours | Milestone |
| :---- | :---- | :---- | :---- | :---- |
| Week 10 | Aug 4–10 | AI Eval \+ Observability \+ GTM Basics | 42 hrs | Measured product \+ 10 customer conversations |
| Week 11 | Aug 11–17 | EC2 \+ S3 \+ IAM (deploy-ready) | 42 hrs | App live at a public URL |
| Week 12 | Aug 18–24 | ECS Fargate \+ GitHub Actions CI/CD | 42 hrs | Auto-deploy on every push |
| Week 13 | Aug 25–31 | Portfolio Polish \+ Launch \+ Next Chapter | 42 hrs | 3 shipped products live, public presence started |

# **Month 1 — June: Claude & Claude Code**

| Goal: By end of June you can build and ship a working AI-powered Python app using the Anthropic API, call tools, write great prompts, use Claude Code as a daily coding partner, and configure Hooks \+ Subagents to run it like infrastructure — not a chatbot. |
| :---- |

## **Week 1 — June 2–8: Foundations \+ The Infrastructure Mindset**

### **What to do**

* Day 1–2: Prerequisites checklist — Python venv, pip, API key, Node.js 18+ for Claude Code, Git repo, VS Code. Understand the AI tool spectrum: Copilot (autocomplete) → Cursor (editor agent) → Claude Code (project-level agentic) → API (fully programmable). Know where each sits before writing a single line of code.

* Day 3–4: How Claude works — tokens, context windows, models (Haiku / Sonnet / Opus and when to use each), statelessness, the messages array, system prompts. Make your first 10 API calls in Python — vary model, temperature, max\_tokens.

* Day 5–6: Make 20 more API calls deliberately — vary system prompts, test multi-turn conversation, measure token usage. Install Claude Code, run /init on your repo, open the generated CLAUDE.md and delete 70% of it. Keep only corrections to real mistakes. Start your daily habit: at the end of every session ask “what did Claude get wrong?” and add it to CLAUDE.md.

* Day 7: Build Week 1 project, document learnings in Claude Cowork, write your first CLAUDE.md retrospective.

### **Week 1 Project**

| Build a Python CLI chatbot using the Anthropic SDK. It must: hold a multi-turn conversation in the terminal, use a system prompt you wrote, print token usage (input/output/total) after every message, and handle API errors gracefully with retries. |
| :---- |

## **Week 2 — June 9–15: API Deep Dive \+ CLAUDE.md Mastery**

### **What to do**

* Day 1–2: Streaming responses — implement with SDK, pipe to a FastAPI endpoint with Server-Sent Events, test with curl and a browser. Understand why streaming matters for SaaS UX.

* Day 3–4: Vision \+ document (PDF) inputs, prompt caching (how to cut costs 90%), Batches API for bulk processing. Token counting before a call. Exponential backoff for rate limits.

* Day 5–6: CLAUDE.md deep dive — the instruction budget (stay under 150 lines), @file references (link to existing docs instead of copying them), subdirectory CLAUDE.md files to scope context per folder. Write a CLAUDE.md for your Week 1 project using these rules. Refine it: every line should be a correction to a real mistake, not generic advice.

* Day 7: Project \+ document.

### **Week 2 Project**

| Build a FastAPI backend that streams Claude responses to a simple HTML frontend (no framework, just fetch \+ EventSource). Add a system prompt that gives Claude a startup-relevant persona. Write a proper CLAUDE.md for this project. Deploy locally and test with a friend. |
| :---- |

## **Week 3 — June 16–22: Prompt Engineering \+ Tool Use**

### **What to do**

* Day 1–2: Master the core prompt techniques: chain-of-thought, few-shot prompting, role prompting, XML tags for structure, output formatting (reliable JSON, markdown). Build a simple prompt eval loop in Python that runs 10 variations and scores outputs.

* Day 3–4: Tool use end-to-end — define tools with JSON Schema, the full tool loop (Claude calls → you run → you return result → Claude continues), parallel tool calls, tool errors, forcing vs letting Claude choose tools.

* Day 5–6: Build 3 custom tools: (1) web search via an API, (2) local file reader, (3) SQLite database lookup. Wire them all together in a single assistant that uses whichever it needs.

* Day 7: Project \+ document.

### **Week 3 Project**

| Build a Python research assistant with 3 tools: web search, file reader, database lookup. It takes a topic, autonomously decides which tools to use, runs them in parallel where possible, and writes a formatted Markdown summary to a new file. |
| :---- |

## **Week 4 — June 23–29: Hooks \+ Subagents \+ MCP \+ June Capstone**

| This is the most important week of the month. You go from “using Claude Code” to “building a Claude Code system.” The infrastructure mindset starts here. |
| :---- |

### **What to do**

* Day 1 — Hooks: Learn the 12 Claude Code lifecycle events (PostToolUse, PreToolUse, PostSessionEnd, etc.). Write your first hook: a PostToolUse hook on Write that auto-runs your Python linter after every file save. Hooks fire unconditionally — they don’t ask Claude, they just run. Understand exit code semantics (0 \= success, non-zero \= block). Add a second hook that blocks dangerous shell commands before they execute.

* Day 2 — Subagents: Create a .claude/agents/ directory in your project. Write two subagent definition files: (1) a code-reviewer subagent scoped to read-only tools using Sonnet, (2) a security-auditor subagent using Opus. Practice the two-Claude review pattern: Session A implements a feature → open a fresh terminal (Session B, no prior context) → Session B reviews the last commit cold as a staff engineer. Notice what it catches that you missed.

* Day 3 — MCP \+ Skills: Learn the skills vs MCP distinction — Skills (markdown files in .claude/skills/) for knowledge/workflows, MCP for live data and real-time actions. Connect Claude Code to a local SQLite database via a Postgres/SQLite MCP server. Connect to your GitHub repo via the GitHub MCP. Practice making Claude Code query live data.

* Day 4–6: June Capstone project — use everything from the month.

* Day 7: Full June retrospective. Update CLAUDE.md with every mistake Claude made this month. Write a hooks file for the next month. Document your subagent setup.

### **June Capstone**

| Build a minimal AI SaaS product: a document Q\&A tool. Users upload a PDF, Claude extracts text and answers questions from it. Stack: FastAPI backend \+ streaming \+ tool use \+ SQLite for conversation history. Use Claude Code (with your CLAUDE.md, hooks, and the two-Claude review pattern) to build it. Goal: ship it locally and have one real person use it. This is your first portfolio project. |
| :---- |

### **June Milestone Checklist**

* I can make Anthropic API calls confidently in Python (streaming, tool use, error handling)

* I have a CLAUDE.md under 150 lines that documents real mistakes, uses @file references, and has subdirectory files

* I have at least 2 hooks running in my project (linter on write, command blocker)

* I have 2 subagents defined in .claude/agents/ and have used the two-Claude review pattern at least once

* I have connected Claude Code to a live data source via MCP

* I have shipped a working AI SaaS app that a real person has used

# **Month 2 — July: Agentic AI**

| Goal: By end of July you can design, build, and deploy a working multi-agent system using Python. You understand the ReAct loop, memory, RAG, orchestration, and can ship an agentic product. |
| :---- |

| Notes discipline: Create week5-notes.md, week6-notes.md, etc. from Day 1 of each week — same structured format as the week2.md and week3.md notes that proved valuable in Month 1. month2/notes.md is a bare outline; the real learning lives in the daily notes. |
| :---- |

## **Week 5 — June 30–July 6: Agent Foundations**

### **What to do**

* Day 1–2: What makes a system agentic. The think → act → observe loop. ReAct pattern — but before building from scratch, open `week3-tools/research_assistant.py`. Read it through the lens of agent theory: it already chains tools over multiple rounds, handles errors, and returns final output. This IS a ReAct agent without the name. Refactor it into a formal ReAct loop (explicit Thought/Action/Observation structure, clean separation of reasoning from tool execution) rather than building from zero. The learning is recognizing what you already built.

* Day 3–4: Prompt engineering for agents — system prompts, output formatting, JSON tool schemas

* Day 5–6: Build a cleaner agent loop in pure Python without a framework, building on what you refactored

* Day 7: Project \+ document

### **Week 5 Project**

| Build a raw ReAct agent in Python from scratch (no LangChain). Give it 3 tools: calculator, web search, and a notes file. Make it solve a 5-step research task autonomously. |
| :---- |

## **Week 6 — July 7–13: Tool Use \+ Memory Systems**

### **What to do**

* Day 1–2: The 4 memory types. In-context, external (vector DB), episodic, semantic

* Day 3–4: Set up Chroma or Qdrant locally. Store and retrieve memories with embeddings

* Day 5–6: Long-term memory agent — agent that remembers across sessions using a vector DB

* Day 7: Project \+ document

### **Week 6 Project**

| Build a personal assistant agent that remembers what you told it in previous sessions. Uses a local vector database for long-term memory. Can answer questions about past conversations. |
| :---- |

## **Week 7 — July 14–20: RAG \+ Knowledge Retrieval**

### **What to do**

* Day 1–2: RAG architecture. Chunking strategies, embeddings, semantic vs keyword search

* Day 3–4: Build a RAG pipeline from scratch in Python with a real document corpus

* Day 5–6: Agentic RAG — agent that decides when and what to retrieve vs answer from memory

* Day 7: Project \+ document

### **Week 7 Project**

| Build an AI customer support bot that answers questions from a knowledge base of 50+ documents. Uses RAG with Chroma. Escalates to a human (simulated) when confidence is low. |
| :---- |

## **Week 8 — July 21–27: Multi-Agent Systems \+ Orchestration**

### **What to do**

* Day 1–2: Multi-agent patterns — orchestrator/worker, supervisor, debate, handoff

* Day 3: LangGraph — building stateful agent workflows as graphs

* Day 4: CrewAI — role-based multi-agent teams

* Day 5–6: Build a multi-agent pipeline with 3 specialized agents

* Day 7: Project \+ document

### **Week 8 Project**

| Build a 3-agent research system: a Planner agent breaks down a topic, a Researcher agent finds information, an Editor agent writes the final report. Orchestrated with LangGraph. |
| :---- |

## **Week 9 — July 28–Aug 3: Advanced Agents \+ July Capstone**

### **What to do**

* Day 1–2: Agent evaluation, cost control, safety layers, prompt injection defense

* Day 3: Browser agents and computer use overview

* Day 4–6: July Capstone

* Day 7: Review \+ July retrospective

### **July Capstone**

| Build and deploy an agentic SaaS product: an AI research assistant that takes a topic, autonomously searches the web, reads sources, builds a knowledge base, and generates a structured report with citations. Deployed with FastAPI. Share the URL with someone. |
| :---- |

# **Month 3 — August: Deploy, Measure, Launch**

| Goal: By end of August your best AI product is live on AWS with an automated deploy pipeline, you can measure whether it works with real eval data, and you’ve spoken to 10+ real users. Speed to deployed beats certification depth for freelance and early startup work. VPC deep dives, Terraform modules, and SAA-C03 prep can be added later if a specific role requires them — they are not needed now. |
| :---- |

## **Week 10 — Aug 4–10: AI Evaluation \+ Observability \+ GTM Basics**

| This week sits between your agentic AI work and AWS deployment intentionally. Technical skills only pay off if you can measure whether they work and get them in front of real users. |
| :---- |

### **What to do**

* Day 1–2: Set up LangSmith or Braintrust. Instrument your Week 9 capstone (agentic research assistant) with structured traces — inputs, tool calls per run, round count, latency, cost per run. Your existing `week2-streaming/modules/prompt_evaluator.py` is already a Haiku-as-judge eval loop. Extend it into a proper agent eval framework: tool call accuracy, round count, cost per run, final answer quality score. This is not starting from zero.

* Day 3–4: Build a cost-per-run dashboard — even a CSV + matplotlib chart is enough. Set a budget threshold that alerts you before a run goes over. Go back to the empty cost fields in your Month 1 and Month 2 retrospectives and fill them in with real numbers from the Anthropic console. Know your actual burn rate before you deploy publicly.

* Day 5–6: GTM basics. Read The Mom Test (or the key chapters — chapters 1, 2, and 5 are the core). Write one landing page for your document Q\&A SaaS (the Month 1 capstone — not a new product). Have 10 real conversations with potential users using the principles from the book: ask about their problems, not your solution. Take structured notes after each conversation.

* Day 7: Write your first public post (LinkedIn or X) about what you built across Month 1 and Month 2. One thing you built, one thing that surprised you, one thing that failed. This is the start of building in public.

### **Week 10 Project**

| Your Month 1 capstone (document Q\&A app) is fully instrumented: every conversation logs tool calls, round count, latency, and cost. You have eval scores for at least 20 test cases. You have notes from 10 customer conversations. You have one live landing page. |
| :---- |

## **Week 11 — Aug 11–17: EC2 \+ S3 \+ IAM (Deploy-Ready)**

### **What to do**

* Day 1: IAM — users, roles, policies, least privilege. Create a deploy role with only the permissions needed to run your app. Understand the difference between a user, a role, and a policy. This is the most important AWS concept.

* Day 2: EC2 — launch an instance, SSH in, install your dependencies, deploy your FastAPI app. Make it run. Do not overthink the networking — a public subnet with a security group that allows port 80/443 and SSH from your IP is enough to start.

* Day 3: S3 — create a bucket, configure it for your app’s PDF storage, wire it into your document Q\&A app to replace local file storage. Test upload and retrieval.

* Day 4–5: Get the full app running end-to-end on EC2 with S3. Fix whatever breaks. SSH into the instance, read the logs, fix the errors. This is the real learning.

* Day 6–7: Project \+ document

### **Week 11 Project**

| Your Month 1 document Q\&A capstone is live at a public URL. Anyone can upload a PDF and ask questions. FastAPI runs on EC2, PDFs stored in S3, SQLite on the instance. You deployed it manually and you understand every step. |
| :---- |

## **Week 12 — Aug 18–24: ECS Fargate \+ GitHub Actions CI/CD**

### **What to do**

* Day 1–2: Docker — write a Dockerfile for your FastAPI app, build it locally, test it. Push the image to ECR (AWS Elastic Container Registry).

* Day 3: ECS Fargate — deploy your container. Fargate abstracts away the server — you give it a Docker image and a task definition, it runs it. No EC2 instance to manage.

* Day 4–5: GitHub Actions — write a workflow that triggers on push to main: runs your pytest suite → builds the Docker image → pushes to ECR → updates the ECS service. Zero manual deploy steps from this point forward.

* Day 6–7: Project \+ document

### **Week 12 Project**

| Full CI/CD pipeline live: push to main → GitHub Actions runs tests → Docker build → ECR push → ECS Fargate deploy. If tests fail, the deploy stops. Zero manual steps. This is the pipeline you will use for every project going forward. |
| :---- |

## **Week 13 — Aug 25–31: Portfolio Polish \+ Real Traction \+ Next Chapter**

### **What to do**

* Day 1–2: Polish all 3 capstone projects for a public portfolio. Write a clean README for each: what it does, the tech stack, how to run it, a screenshot or demo GIF. Record a 2-minute screen recording for each. Make sure all 3 are live and accessible. These are your portfolio pieces — they need to be presentable to a client or early employer on short notice.

* Day 3–4: Build in public. Write 3–5 posts (LinkedIn or X) across the week covering: what you built, what you learned, one thing that surprised you, one mistake you made and how you fixed it. Tag them consistently. This is how you start building an audience and a track record that is visible to people who might hire or fund you.

* Day 5–6: Plan what’s next. What freelance or startup opportunities are you going after? What would you build next if you had a customer? What would you need to learn for a specific role (cloud cert, Kubernetes, a new framework)? Write it down as a concrete 30-day plan.

* Day 7: Full summer retrospective. What you built. What you know. What’s next. Read back through your Month 1, Month 2, and Month 3 retrospective notes and write one final summary: the three things you are most proud of, the three things you would do differently, and the one person you want to show all of this to.

### **Summer Final Capstone**

| All three capstone products are live, polished, and publicly accessible. Your agentic research assistant is containerized and auto-deployed via GitHub Actions to ECS Fargate. Your document Q\&A SaaS has eval instrumentation and a landing page. You have spoken to 10 real users. You have started building in public. This is a portfolio that reflects real skills, not tutorial completions. |
| :---- |

# **Best Learning Materials**

Use these alongside Claude as your primary teacher. Think of Claude as your mentor who explains everything — these materials give you structure, practice questions, and visual references.

## **Claude & Anthropic API**

| Resource | What You Learn | Format | Priority |
| :---- | :---- | :---- | :---- |
| Anthropic Documentation | Official API reference, guides, cookbook examples | docs.anthropic.com | ⭐⭐⭐ Must-read |
| Anthropic Cookbook (GitHub) | Real Python code examples for every API feature | GitHub repo | ⭐⭐⭐ Must-use |
| Claude Code Docs | Official Claude Code CLI guide and CLAUDE.md spec | docs.anthropic.com | ⭐⭐⭐ Must-read |
| Prompt Engineering Guide | Anthropic’s own prompting best practices | docs.anthropic.com | ⭐⭐ Essential |
| python-anthropic SDK (GitHub) | Source code and examples for the Python SDK | GitHub repo | ⭐⭐ Reference |

## **Agentic AI**

| Resource | What You Learn | Format | Priority |
| :---- | :---- | :---- | :---- |
| LangChain / LangGraph Docs | Orchestration framework, agent patterns, state graphs | python.langchain.com | ⭐⭐⭐ Must-read |
| CrewAI Documentation | Role-based multi-agent framework with examples | docs.crewai.com | ⭐⭐⭐ Must-read |
| Hugging Face Agents Course | Free course: tool use, ReAct, multi-agent systems | huggingface.co/learn | ⭐⭐⭐ Must-do |
| LlamaIndex Docs | RAG pipelines, knowledge retrieval, agentic RAG | docs.llamaindex.ai | ⭐⭐ Essential |
| ReAct Paper (arXiv 2022\) | Original paper behind the ReAct agent pattern | arxiv.org | ⭐ Recommended |
| Lilian Weng’s Agent Blog | Deep technical overview of LLM agents and memory | lilianweng.github.io | ⭐⭐ Essential |
| mem0 Documentation | AI memory layer for persistent agent memory | docs.mem0.ai | ⭐⭐ Essential |
| LangSmith Docs | Agent tracing, eval datasets, cost tracking per run | smith.langchain.com | ⭐⭐⭐ Must-use (Week 10) |
| Braintrust Docs | Alternative eval platform — structured traces, scoring, dashboards | braintrust.dev | ⭐⭐ Essential (Week 10) |
| The Mom Test (book) | How to talk to customers without getting lied to — core GTM skill | Rob Fitzpatrick | ⭐⭐⭐ Must-read (Week 10) |

## **AWS & DevOps**

| Resource | What You Learn | Format | Priority |
| :---- | :---- | :---- | :---- |
| AWS Documentation | Official service docs for EC2, S3, IAM, ECS, ECR — bookmark and search constantly | docs.aws.amazon.com | ⭐⭐⭐ Must-use |
| AWS Skill Builder (Free) | Official AWS learning platform — use the EC2, S3, IAM, and ECS labs specifically | skillbuilder.aws | ⭐⭐ Essential |
| GitHub Actions Docs | Workflow syntax, secrets, ECR deploy actions | docs.github.com/actions | ⭐⭐⭐ Must-read |
| AWS Workshops (workshops.aws) | Free hands-on labs — focus on ECS Fargate and IAM labs | workshops.aws | ⭐⭐ Essential |
| Stephane Maarek (Udemy) | Best SAA-C03 video course — defer until a specific role requires the cert | Udemy video course | ⭐ Defer |
| Tutorial Dojo Practice Exams | Best SAA-C03 practice tests — defer until cert prep is needed | tutorialsdojo.com | ⭐ Defer |
| Terraform Docs \+ Registry | Official Terraform reference — defer until a role requires IaC | registry.terraform.io | ⭐ Defer |

## **YouTube Channels to Follow**

* Fireship — fast, clear explainers on every tech concept (great for mental models)

* TechWorld with Nana — best DevOps, Docker, Kubernetes, CI/CD tutorials on YouTube

* NetworkChuck — AWS and networking concepts explained with energy

* AI Jason — agentic AI builds, LangChain, Claude, practical agent tutorials

* Sam Witteveen — deep dives into LLM APIs, Claude, Gemini, agent patterns

# **How to Use Claude Throughout the Summer**

## **Claude as Your Teacher (claude.ai chat)**

* Paste the full learning prompt for each skill at the start of each month

* At the start of each day, tell Claude: “I’m on Week X, Day Y. Yesterday I learned Z. What’s today’s plan?”

* When you hit a concept you don’t understand, ask: “Explain \[X\] like I’m a smart non-expert. Give me an analogy and a Python example.”

* At the end of each topic ask: “Quiz me on \[topic\]. 5 questions, increasing difficulty.”

* When you finish a week, ask: “I just finished Week X. Summarize what I should know and give me 3 things to review.”

## **Claude Code as Your Coding Partner**

* Write a CLAUDE.md at the root of every project. Include: project goal, tech stack, file structure, commands to run, things Claude should never change

* Start every session: “Read CLAUDE.md and tell me what we’re building today”

* When stuck on a bug: paste the error, the file, and say “Find the root cause and fix it”

* Use it to scaffold entire apps: “Create a FastAPI app with these 5 endpoints, SQLite database, and Pydantic models”

* Use it to write tests: “Write pytest tests for every function in this file”

* Use it to refactor: “This function is too long. Break it into smaller functions with clear names”

## **Claude Cowork for Documentation**

* Create one living document per skill: “Claude Mastery Notes”, “Agentic AI Notes”, “AWS Notes”

* At the end of each day, open Cowork and say: “Add today’s learnings to my notes. Here’s what I covered: \[paste summary\]”

* Use it to maintain a “Project Registry” — every project you build, what it does, the GitHub link, key learnings

* At the end of each week, ask Cowork to generate a weekly summary you can share on LinkedIn or X

| Pro tip: Build in public. Post one thing you learned every day on X or LinkedIn. Tag it \#100DaysOfAI or \#BuildingWithClaude. This compounds your learning, builds your audience, and keeps you accountable. Your capstone projects are your portfolio. |
| :---- |

# **Milestones & What Success Looks Like**

## **End of June — You can:**

* Make API calls to Claude in Python with confidence

* Write system prompts that reliably shape Claude’s behavior for a product

* Build a streaming FastAPI backend with Claude integrated

* Use tool use to give Claude the ability to take real actions

* Use Claude Code daily to build 2–3x faster than before

* Ship and demo a working AI-powered SaaS MVP

## **End of July — You can:**

* Design and build a custom AI agent loop from scratch in Python

* Give agents persistent memory using vector databases

* Build a RAG pipeline over real documents

* Orchestrate 3+ agents working together on a complex task

* Deploy an agentic web application that real users can try

* Explain agent architecture to a technical interviewer or investor

## **End of August — You can:**

* Deploy any Python app to AWS (EC2, ECS Fargate) with confidence — manually and via automated pipeline

* Build a GitHub Actions CI/CD pipeline from scratch that runs tests, builds Docker, and deploys to ECS Fargate on every push

* Instrument an AI agent with structured evals — tool call accuracy, cost per run, round count, quality score

* Show a real user pipeline: landing page, 10 customer conversations, structured notes on what they said

* Understand IAM and S3 well enough to configure least-privilege access for a production app

* Show a portfolio with 3 shipped, live, polished AI products that you can demo to a client or investor today

* Note: VPC deep dives, Terraform, RDS, and SAA-C03 prep are deferred — add them if a specific role requires them, not before

| By September 1st you will have built more real AI products than most people with 2 years of experience. The difference is not talent — it is focused, deliberate, daily practice with the right tools. |
| :---- |

Summer 2025 Master Plan — Built with Claude