# Three-minute poster talk

About 350 spoken words, targeting roughly three minutes at 120–130 words per
minute with brief pauses for pointing. Bracketed cues are not spoken aloud.

## Script

[Point to the title, then panel 01 on the left.]

Hi! Our project asks a simple question: when an AI agent uses several browser
tabs, what actually makes it work better?

Imagine comparing product prices and posting a summary to a forum. The agent
needs to keep track of several pages and coordinate its actions.

We built a browser-agent framework and 167 tasks from 14 templates, using
self-hosted shopping and forum websites from WebArena-Verified. These are working
web applications. We check success automatically against known answers and the
final website state. These experiments use existing models without extra training.

[Point to panel 02 (bottom left), then the bar chart in panel 03 (center).]

We compared four setups: a single-tab agent, a basic multi-tab agent, multi-tab
with a scheduling prompt, and a planner with workers.

With DeepSeek Flash, prompted multi-tab reached 97 percent success, compared
with 84.4 percent for single-tab, while using fewer model calls.

But these setups change several things at once. So, what explains the gain?

[Point to panel 04, the two-by-two grid in the lower center.]

We ran a controlled experiment on 28 tasks, keeping the prompt, tools, and action
limits fixed. All physical tabs stayed open.

We varied two things: whether the latest observation from each tab stayed in
the agent's context, and whether actions across tabs ran sequentially or
concurrently.

Retaining observations improved success by about 11.3 percentage points.
Concurrent execution's estimated effect was only 0.6 points, with an interval
that included zero.

So, in this experiment, keeping page information available mattered. A success
benefit from concurrent execution remained uncertain.

[Point to panel 05 on the right: the model grid, then the ledger plot.]

We also tested GLM Flash and Qwen. The benefits varied by model. Qwen showed large
gains, although its single-tab baseline often hit the turn limit.

Our subtask ledger checks tab ownership, completion, and repeated writes. It
helped Qwen, while its benefit on the strong DeepSeek baseline remained unclear.

[Briefly indicate panel 06 (bottom right), then the official-task numbers at the bottom of panel 05.]

Saved traces showed repeated writes and workers undoing each other's cart
updates. Our 100-case AI review still needs human adjudication.

On 126 official shopping tasks, the improvement was small and uncertain, so
broader generalization remains open.

[Wrap up.]

Our contribution is a reusable framework, a controlled task suite, and experiments
that separate observation retention from execution concurrency. Together, they
show which design choices help, and where the evidence is still limited.

Thanks!

## Rehearsal notes

- Follow the bracketed cues; the mechanism experiment is the main result.
- Say “percentage points” for differences between success rates.
- The 97% result is from the custom suite; the 126 official tasks are a separate study.
- “Observations” means the page information supplied to the model. Physical tabs
  remain open in every mechanism condition.
- Model shorthand follows the poster: DeepSeek-V4.1-Flash, GLM-5.3-Flash, and
  Qwen3.6-35B-A3B. GLM-5.3 is the separate AI failure reviewer.
- Numerical and scope claims follow `poster.html` and the completed reports;
  this script adds no experimental claims.
