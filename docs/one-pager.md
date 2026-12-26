# A support bot that answers from any database

**Ekam AI Build Sprint, 25 December 2026**

## What it is

You give it a database it has never seen, and it answers customer questions from it in plain English. It works out the tables and columns by itself, writes one read-only query, runs it, and replies with the answer. It cannot change or delete anything in the database.

## What a judge will see

They paste a database address, type something like "which products have fewer than 10 units left", and get the answer in about half a second. Beside the answer they can see the exact query the bot wrote, which is the honest part: the number is traceable, not guessed.

If the AI model is unavailable, or its daily allowance is used up, the bot still answers using simpler keyword logic instead of returning an error. It says so when it does that.

There is a 77 second video in the project showing this happening live against a real Postgres database, including one question answered with the model and one answered by the fallback.

## What is finished

- Reading an unknown database: tables, columns, links between them, row counts.
- Writing one safe query per question, and refusing anything that would write.
- Answering in a sentence a customer can read.
- A scored test: 8 of 8 questions right with the model, against 4 of 8 with the keyword fallback alone.
- The demo video, and a one-command script that re-records it.

## What is not finished

- **It is not deployed.** That needs his approval, and it is the one thing standing between a working project and a submitted one.
- The organisers have not published their exact request format yet. The bot accepts several likely shapes so it should not matter, but it is unconfirmed until they do.
- Their practice data is not out yet either, so the scoring is on our own eight questions, not their set.

## What deploying would involve

1. A **private** GitHub repository with this code in it.
2. A free account on Render (a hosting service). No card, no payment.
3. Ten minutes: connect the repository, paste the AI key into Render's settings page, click deploy.
4. One address like `something.onrender.com` to put in the submission form.

Nothing is public until that happens, and it can be taken down in one click.

## The one thing worth thinking about first

A public address means anyone who has the link can ask it questions, and every question spends a little of the free AI allowance (100 questions a day per model). There is **no card attached to that account**, so it cannot cost money. The worst case is that the allowance runs dry while judges are testing it.

What I would do about that before switching it on:

- a password-style token that the organisers get along with the address, so only they can call it;
- a per-visitor limit so one person cannot empty the allowance;
- the second AI provider already wired as a backup, so a dry primary still answers.

That is about half an hour of work and I would rather do it before the address exists than after.
