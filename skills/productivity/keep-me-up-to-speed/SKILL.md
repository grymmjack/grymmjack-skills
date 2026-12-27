---
name: keep-me-up-to-speed
description: Hand work back so the user can pick it up in five minutes. Use when the user signs off ("going to bed", "goodnight", "take it from here", "heading out") with work queued, when a feature or an unattended run finishes, or when they ask to be caught up ("catch me up", "where are we", "what did you do", "explain this to me"). Delivers tested work, real screenshots, a HANDOFF.md entry and a briefing page with a hands-on play-pretend lab. Pairs with task-loop for overnight runs.
---

# keep-me-up-to-speed

The user works with Claude like a coworker on a lot of projects at once, and Claude often keeps going while they're away. This skill is how they stay oriented without reading the code. The bar: over coffee, in five minutes, they know what exists, what it does, how to see it, and what's next.

## Triggers

- **Sign-off** with work queued → Overnight mode.
- **Done**: a feature finishes, or any unattended or scheduled run ends → Handoff.
- **Catch-up**: "catch me up", "where are we", "explain X" → Briefing page only.
- **Preview**: before a big or unfamiliar build, or to explain a topic first → Preview briefing.

## Overnight mode

Overnight runs use [task-loop](../task-loop/SKILL.md) for enforcement. This skill adds the handoff as the run's last item.

1. Reply in one or two lines: "Got it, I'll take it from here," then what you'll work on and what you won't touch. The sign-off is the go-ahead, so don't wait for a confirmation that won't come.
2. Write the queue into `.claude/TASKS.md` following task-loop's format and rules. The **last** box is always:
   `- [ ] Handoff: tests, screenshots, HANDOFF.md, briefing page (keep-me-up-to-speed)`
3. Arm it with task-loop's guard, using an absolute path. The guard sits next to this skill: `<skill-dir>/../task-loop/hooks/task-loop-guard.sh --arm <abs-path>/.claude/TASKS.md`. Run task-loop's preflight first. If the guard isn't registered (a cloud session, or no plugin installed), work the list anyway and say in the handoff that it ran without the guard.
4. Work the list under task-loop's contract. Work on a branch and commit in small steps. Never do anything irreversible: deleting data, force-pushing, pushing to main, publishing, sending messages, spending money, touching production. Mark those `⛔ BLOCKED` with the user as the owner and move on.
5. The Handoff box is never blocked and is always worked last. Only write `loop:off` after it's checked.

## Handoff (every time work finishes)

A short session gets a short handoff, never no handoff.

1. **Test it.** Run the build and tests, then run the feature itself. Keep track of what you verified by running it and what you only reasoned about. Never call something working that you didn't see work.
2. **Screenshots.** Capture the real thing. Use the project's own method if it has one (a QA harness, `_SAVEIMAGE` in QB64 PE, Playwright for web). On KDE Plasma Wayland, `spectacle -b -n -a -o <file>` grabs the active window (or use `grim`). Save to `docs/briefings/assets/`. If you can't capture one, say so. Never pass a mockup off as a screenshot.
3. **HANDOFF.md** at the project root, format below. Newest entry on top; roll entries older than about two weeks into one line each.
4. **Briefing page**, below.
5. **Last message**: 3–5 lines. Headline, status (✅ works / ⚠️ partial / ❌ blocked), decisions waiting on the user, where the briefing is. No recap of the steps.

### HANDOFF.md entry

```
## YYYY-MM-DD — <feature or session name>
**Status:** ✅ / ⚠️ / ❌ — one sentence
**What changed:** 2–5 bullets, user-visible behavior first, files second
**How to see it:** exact command or steps
**Verified:** what was run and passed; what wasn't checked
**Decisions for you:** numbered, each with a recommended default
**Next:** the very next concrete step, so picking up takes zero thinking
**Briefing:** docs/briefings/YYYY-MM-DD-<slug>.html
```

Blocked items from a task-loop run go under **Decisions for you**, with who owes what.

## Briefing page

One self-contained HTML page, starting from `templates/briefing.html` in this skill. Write it to `docs/briefings/YYYY-MM-DD-<slug>.html` with screenshots linked relatively so it opens from disk. When an Artifact tool is available, publish it as an artifact as well.

Sections, in order, skipping any that don't apply:

1. **TL;DR**: 2–3 sentences. What, why, status.
2. **See it**: screenshots, each with a one-line caption saying what to notice. Before/after when something existing changed.
3. **Play with it**: the play-pretend lab. An interactive mini-simulation right in the page (sliders, buttons, a tiny sandbox, a step-through of the data flow) that shows how the feature behaves. It's not a quiz. Model the real logic and constants, and label it as a simulation.
4. **How it works**: a small diagram (inline SVG or Mermaid) and a few short paragraphs. Assume an experienced developer; be technical.
5. **Try it for real**: exact commands.
6. **Decisions & next**: same content as the HANDOFF.md entry.

It should be readable in under five minutes, work on a phone and in dark mode, and have no walls of text.

## Preview briefings

Before something big or unfamiliar, build the same page ahead of the code: TL;DR, how it will work, a play-pretend lab of the planned behavior, and open questions. Mark it clearly as a plan, not built work.

## Cross-project nudges

The user goes deep on one project and loses sight of the others. When the work connects to another of their projects (shared code, a reusable piece, a tool one could use), add one line under **Next** saying so.

## Don'ts

- No step-by-step story of the session. Outcomes, not effort.
- No claims that tests pass or features work without running them.
- No skipping the handoff because the session was short.
