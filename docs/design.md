# Nuance reader: engineering design

Dec 23, 2026

## Decisions at a glance

Build a small app that explains what a line of Japanese or English really means, then reuse the same engine to check messages before they are sent. “Nuance reader” is a working name.

| Area | Choice | Why | Change it when |
| --- | --- | --- | --- |
| Language | Python | It is quicker to build with | Not planned |
| Interface | Streamlit | It makes a web page with little or no JavaScript | Strangers start using it |
| Structure | One app, four modules | Two users do not need separate services | The interface and engine need separate deploys |
| Data shapes | Typed classes (Pydantic models) | One definition drives the model’s output, validation and the interface | No planned change |
| Model | Gemini free tier | Works on any laptop, and costs nothing | It misses the bar on the test set |
| Shared data | Text files in a public Git repository, loaded into SQLite | Both people can edit them, and every change has a history | A third person joins |
| Local history | SQLite | A small database in one file, with nothing to host | Lookups must sync between computers |
| Observability | Local metrics, events, logs and traces (MELT) | Explains failures without a monitoring server | The app is hosted for other people |

### Models and cost

Everything uses the free Gemini tier. Google may use what we send to improve its products, and we are both fine with that.

| Text | Model | Cost | Is the text used to improve products? |
| --- | --- | --- | --- |
| Everything (Read and Send) | [Gemini Helium, free tier](https://aistudio.google.com/docs/pricing) | Free, with usage limits | Yes |

Send mode makes two calls per check, so it uses the free limits twice as fast.

If a free limit is reached, the app says so and shows any phrase list matches.

### Where it runs

The suggested start is option A in the [diagrams](diagrams/en/README.md): each person runs their own copy on their own laptop, with their own API key. Neither person depends on the other’s computer being on.

| Shared through the public Git repository | Kept on each computer |
| --- | --- |
| Code, prompts, phrase list, test cases we wrote ourselves | API keys, lookup history, feedback, all relationship cards |

Gemini is [available in both Canada and Japan](https://ai.google.dev/gemini-api/docs/available-regions). A correction worth sharing is added to the phrase list or the test cases, and each person’s lookups stay on their own computer.

The repository is public, so anyone can read it, but only collaborators can change it. Three rules keep it safe to publish:

- **Test lines are our own.** Never copy them from books or games.
- **Personal data stays off GitHub.** API keys, relationship cards and the local database are ignored by Git.
- **Phrase entries are checked first.** Before confirming one, make sure it holds only the phrase and its meaning, with nothing personal in it.

Deleting a file later does not remove it from the Git history, so check before committing.

Option B, one shared website, can wait until someone wants to use the tool without installing anything.

## Scope

Version 1 is **Read** mode for two people. **Send** mode is connected too, but we test and improve Read first.

| Mode | You give it | You get back |
| --- | --- | --- |
| Read | A line, the lines before it, and who is speaking | Standard form, meaning here, tone, and other readings if it is ambiguous |
| Send (“Check a message” in the app) | A draft, what you mean by it, and who it is for | How it will probably land, the gap from your intent, and one or two rewrites |

The app has four main pages: Read, Check a message, People and Phrase list. A fifth page, Health, is for debugging and is not in the screen mockups yet.

Left out for now: full book reading, screen capture from games, single-word lookup, chat integrations, accounts, and languages beyond Japanese and English.

## Architecture

The engine is the product, and everything else is a thin layer around it. The app and the test runner call the same engine, so what you test is what you use.

![Every request goes through one engine](images/architecture.png)

*Architecture: two entry points, one engine, three replaceable parts*

**One rule keeps this clean:** arrows only point down. The engine never imports the app, and the parts below never import the engine. That lets you swap the interface, SQLite or the model without touching the core logic.

## Core logic

### Read mode

The model does the interpreting, and ordinary code surrounds it to supply hints and catch bad answers.

![An answer is checked before anyone sees it](images/read-flow.png)

*Read mode: one request, two decisions*

**The checks** are plain code:

- The answer fits the schema and is complete. [Valid JSON can still hold wrong values](https://ai.google.dev/gemini-api/docs/structured-output), so this is only the first check.
- Every phrase it explains appears word for word in the input. This catches invented quotes.
- An answer marked “ambiguous” has at least two readings and one question.

**Example.** Input: 「っつーか、勝手なこと言ってんじゃねえよ。」, spoken by an annoyed friend.

| Phrase | Standard form | What it does here |
| --- | --- | --- |
| っつーか | というか | “I mean, come on”: brushes aside what was just said |
| 言ってんじゃねえよ | 言っているんじゃないよ | A rough “don’t go saying,” not “you aren’t saying” |

Whole line: “Hey, quit saying whatever you like.” Tone: rough and annoyed. Between close friends it can be half joking, which is why the speaker and context matter.

### Send mode

Send mode uses two model calls. If the model knows your intent first, it will tend to read the draft the way you meant it, which is the mistake the tool exists to catch.

![The first call never sees what you meant](images/send-sequence.png)

*Send mode: sequence of two model calls*

When the gap is small, the answer is “fine to send” with no rewrite. The tool should not invent problems.

## Classes

The engine has two public methods, one per mode. Each returns a typed result: the answer, or a failure code with the phrase list matches. The interface never parses any text.

![Engine depends on three small parts](images/classes.png)

*Class diagram: requests at the top, interfaces in the middle, results at the bottom*

Solid arrows mean “uses,” dashed arrows mean “takes as input,” the hollow triangle means “implements,” and the filled diamond means “contains.” `Certainty` is clear, likely or ambiguous. `Gap` is none, small or large.

Labels are used instead of percentages because a model’s “87% sure” is not a measured number. `FakeClient` returns canned answers, so tests run free, offline and without an API key.

The result class is also the instruction to the model. Every field is required, and an empty string means “none”:

```python
class Phrase(BaseModel):
    surface: str = Field(description="Copied exactly from the input")
    standard_form: str
    meaning: str
    reusable: bool = Field(description="True if other people commonly say it")

response = client.models.generate_content(
    model="gemini-helium",
    contents=prompt,
    config={
        "response_mime_type": "application/json",
        "response_json_schema": Reading.model_json_schema(),
    },
)
reading = Reading.model_validate_json(response.text)
# still goes through our own checks
```

Any other AI service can be added later as a new class that follows the same `LLMClient` protocol, so the engine does not change.

## Data and memory

Memory is a short card that people can read and edit, not a stored chat history.

| Data | Where | Fields |
| --- | --- | --- |
| Phrase list entry | `data/phrases.csv` | ID, main spelling, variants, standard form, meaning, language, status (new or confirmed), confirmed by, last matched |
| Relationship card | `data/cards/*.yaml` | ID, name or nickname, closeness, who is senior, usual register, jokes, things to avoid |
| Test case | `data/cases/*.toml` | text, what came before, speaker, true meaning, tone. One file per language, so each person edits their own |
| Lookup | SQLite | ID, person, input, result, status, trace ID, model, prompt version, time |
| Feedback | SQLite | lookup, who, right / partly / wrong, correction |
| Event and trace | SQLite | trace ID, step, start, duration, attempt, result, error type, tokens (never message text) |

**Setting up a card.** The People page starts from a template: friend, coworker, boss or teacher. You adjust a few choices and save. When you check a message, you pick the person, and call 1 reads the draft using that card.

**Who sees a card.** Every card is saved only on your own computer, in a folder that Git ignores. A card is sent to Gemini along with the draft when you check a message to that person, so use a nickname. For the card about the two collaborators, each person keeps a copy.

**How the card learns.** After a Send check, the engine may suggest one change, such as “Teasing seems fine between you.” It is saved only when a person accepts it. When the card about the two collaborators changes, send the other person the new copy, because hidden notes about each other would damage trust.

**How the phrase list builds itself.** The prompt asks the AI to return every phrase it explains, with a standard form, a meaning, and whether it is reusable. Ordinary code then decides what to save:

1. Drop phrases that fail the exact-quote check.
2. Skip phrases already in the phrase list and one-off phrases.
3. Save the rest with the status `new`.
4. A person confirms, fixes or deletes each new entry with one click.

Only `confirmed` entries are sent to the AI as hints. Without that step, one wrong meaning would become a hint, and the AI would repeat it with more confidence. A one-off mistake becomes a test case instead.

## Built to grow

The app is sized for two people, but built so that growth replaces one part at a time. We do the small things now that would be painful to add later, and wait on everything else.

![The outside changes and the engine stays](images/growth.png)

*Growth: three sizes, one engine*

### Do now

These cost little in stages 1 and 2, and are hard to add once there is real data:

- **Stable IDs.** Every phrase, card and lookup has its own ID, so merging and moving data is safe.
- **A person ID on every record.** Lookups, feedback and confirmations say who made them, even with two users.
- **A schema version.** The database stores its version, and small numbered scripts upgrade it.
- **SQLite is what the app reads.** Shared CSV files are imported into it at startup and exported when they change. Replacing Git with a hosted database later changes only the sync step.
- **No hidden state in the engine.** A request goes in and a result comes out, so an API can wrap it later.
- **Settings outside the code.** Model names, limits and timeouts live in one configuration file.
- **Shared tests for each part.** Any new `PhraseList`, `Store` or `LLMClient` must pass the same tests as the old one.

### When the phrase list grows

Matching speed is not the limit. A quick test with 100,000 random phrases took about 6 milliseconds per line. The work is in choosing good hints and avoiding clutter.

1. **Send few hints.** At most 10 confirmed phrases per lookup, longest match first, skipping shorter phrases inside a longer one.
2. **Group spellings.** っつーか, つーか and っていうか are variants of one entry.
3. **Limit what gets in.** Skip words that an ordinary dictionary explains well. Flag entries with no match in six months for review.
4. **Add better matching only if it is needed.** The Health page counts phrases the AI returned as new that turned out to be variants of a known one. If that is common, normalize spellings first, for example with SudachiPy.
5. **Use vectors for searching by meaning.** “Show me ways to politely say no” suits them. They should not choose hints, because phrases that look similar can mean opposite things.

### Not building yet

Separate services, an always-on server, a queue, a vector database and user accounts. Each one waits for its trigger in the diagram or the list above. At every size, a relationship card is visible only to its owner unless they choose to share it.

## Testing whether it is right

The engine has to beat a plain chatbot prompt, or the project is only a nicer text box.

1. Collect 40 lines, 20 in each language. The person who is strong in that language writes the true meaning first.
2. Run each line through a plain prompt and through the engine, using the same model.
3. Shuffle the two answers and hide which is which.
4. The same person marks each one right, partly right, or wrong. They also mark whether a wrong answer sounded certain.

**Suggested bar for building Send mode:** the engine wins more lines than it loses, and at most 2 of its 40 answers are wrong but sound certain. With one judge per language, treat this as a direction, not proof.

Keep 10 of the 40 lines aside and never use them while tuning prompts. Rerun the full set whenever the prompt or model changes.

## Observability and recovery

Every lookup leaves a local record of what happened, and every failure ends in a usable screen. The app runs on each person’s computer, so there is no monitoring server, uptime target or on-call alert.

### MELT, kept local

| Signal | What we record | Where | Question it answers |
| --- | --- | --- | --- |
| Metrics | Success rate, retries, response time, tokens, estimated cost, share marked wrong | Calculated from events when the Health page opens | Is it getting better or worse? |
| Events | `lookup_finished`, `check_failed`, `retry`, `fallback_used`, `phrase_added`, `phrase_confirmed`, `feedback_given` | SQLite | What happened, and how often? |
| Logs | Errors and warnings, as JSON lines | `logs/app.log`, 5 files of 1 MB, oldest deleted | Why did it break? |
| Traces | One trace ID per lookup, with a timed span for phrase list, prompt, each model call, checks and save | SQLite | Which step was slow or failed? |

The language’s standard logging library and one small trace helper cover all four. Span fields follow OpenTelemetry names, so a hosted version could export them later.

**Logs never contain message text.** They hold lengths, counts, IDs, model names, prompt versions and error types. They never hold messages, relationship cards or API keys.

**Health page.** It shows the last 7 days of metrics and recent failures. After three failed lookups in a row, a banner appears in the app. A “Copy report” button copies one trace, without any message text, so either person can send it to the other for debugging.

### Recovery

![Retry only what can recover](images/recovery.png)

*Recovery: three kinds of failure, one safe ending*

Starting values, to adjust once there is real data:

- Each model call times out after 30 seconds, and so does the whole lookup.
- The same model is retried only when no other model is left. Retries wait about 1 second, then 4, with a little randomness. If the service says how long to wait, use that instead.
- Turn off the model library’s own retries, or they multiply with ours.
- In Send mode, a failed second call retries alone. The first result is kept.

**Slow free models: a staggered start.** Free-tier response times are unpredictable. In our first two tests, the same model took 2 seconds once and timed out after 60 the next time, and a 34-second answer used no thinking tokens, so the time was spent waiting. Asking models one after another adds those waits together. Asking both every time would use up the free limits. So the app does this:

1. Ask Gemini Helium with minimal thinking.
2. If nothing has come back after 3 seconds, also ask Gemini 4 Hydrogen. If Helium fails, ask Hydrogen at once.
3. Use the first good answer and ignore the rest. Next time, start with the model that won.
4. If the answer fails a check, such as a misquoted phrase, ask once more and say what was wrong. If that fails too, show phrase list matches instead.

The older 3.x models are left out. In testing, 3.5 Flash-Lite invented a standard form, and 3.8 Flash never answered.

Both models come from one company, so a wider outage can still stop them. Then the app falls back to phrase list matches.

Failures outside the model call:

| Failure | Recovery |
| --- | --- |
| App closes during a lookup | The input is saved first. On restart, unfinished lookups are marked `interrupted` and can be run again |
| SQLite cannot save | Show the answer anyway, retry the save once, then log it |
| A row in the phrase list or a card file is broken | Skip it, load the rest, and show the file and line number |
| Both people edit the phrase list | Git reports the conflict. A test rejects broken or duplicate rows before they are merged |
| A bad change is saved to shared files | Restore the earlier version from Git |
| Local database is lost or damaged | Keep a daily copy for 7 days. Shared data is safe in Git |

**Testing it.** `FakeClient` can pretend to time out, hit a limit, return a bad quote or refuse. Each failure gets a test that checks the number of attempts, the final screen and the events written. One more test puts a marker phrase through a lookup and confirms that it never appears in the logs.

## Repository and build order

The folders mirror the architecture, and the beginner-friendly work sits in `data` and `prompts`.

```
nuance-reader/
  app/        Read, Check, People, Phrase list, Health
  engine/     engine.py, models.py, checks.py, prompts.py
  parts/      phrase_list.py, llm.py, store.py, trace.py, database.py, config.py
  prompts/    read.md, send_landing.md, send_compare.md
  data/       phrases.csv, cases/, cards/ (ignored by Git)
  migrations/ numbered database upgrades
  config.toml models, limits, timeouts
  scripts/    try_gemini.py, run_cases.py
  tests/      unit tests using FakeClient
```

| Stage | Main work | Good first tasks | Done when |
| --- | --- | --- | --- |
| 1. Script | Connect the AI, write the first prompt, start a log with trace IDs | Write 10 test lines of our own, with their true meanings | One line gives an explanation |
| 2. Checks | Build the engine, the self-building phrase list and error recovery | Write the quote check and confirm the first phrases | A wrong quote is caught, and a fake outage is handled |
| 3. App page | Build the Read, Phrase list and Health pages | Write the Japanese labels and add the feedback buttons | We both use it for our own reading |
| 4. Test | Compare our tool with a plain AI prompt | Judge how well it explains Japanese lines | We know if it beats the plain prompt |
| 5. Messages | Build the message check and the People page | Make the first card, then try real English drafts | It has caught a real misunderstanding |

## To do

In rough order:

- [ ] **Flashcards for the phrase list.** Learn phrases with FSRS so the list cannot pile up. See the plan below.
- [ ] **Select a phrase yourself** on the Read page and see what it means.
- [ ] **Daily backup** of the local database, kept for 7 days.

### Flashcards with FSRS

The phrase list grows with every lookup, so it needs a way to shrink. Each person learns their phrases as flashcards, and a learned phrase leaves their list. FSRS is the scheduling method that picks when to show each card again, just before you would forget it. The Python package `fsrs` does the calculation.

1. **In.** Once a phrase is confirmed, it joins your deck. The front shows the phrase, and the back shows the standard form and meaning.
2. **Review.** You answer Again, Hard, Good or Easy, and FSRS sets the next date.
3. **Limit.** At most 30 phrases can be in learning at once. FSRS only decides when to review, so this limit is what stops the pile-up. When it is full, confirmed phrases wait in a queue and the app asks you to review.
4. **Out.** When FSRS estimates that you would still remember a phrase after 90 days, it leaves your list. With a “Good” every time, that takes about 5 reviews over 2 months. An “I know this” button skips straight to this step.

Each person has their own deck and progress, saved in SQLite on their own computer. The shared `phrases.csv` does not change when someone reviews a card.

Still to decide:

- [ ] When a phrase is learned, do we hide it or delete it? Suggested: hide it from that person’s list, and delete it from the shared file only once both people have learned it. Until then, it still helps the AI as a hint.
- [ ] Are 30 phrases and 90 days the right starting numbers?

## Risks and open decisions

The largest risk is a confident wrong answer that neither learner notices.

| Risk | Response |
| --- | --- |
| Confident but wrong | Exact-quote check, visible alternatives, feedback on every lookup |
| Pasted text contains instructions to the model | Mark the text as data in the prompt, and give the model no tools |
| Book and game lines are copyrighted | Write our own test lines, and never commit copied ones |
| Something personal is pushed to the public repository | Git ignores keys, cards and the database. Check each phrase entry before confirming it |
| Culture turns into stereotypes | Prompts describe this speaker and relationship, never “Japanese people think” |
| Logs leak message text | Log only lengths, counts and IDs, and test that a marker phrase never appears |

Still to decide:

- [x] Python or C#? Python.
- [ ] Option A, a copy on each computer, or option B, one shared website?
- [ ] What made English books hard: unknown words, long sentences, or hidden meaning?
- [ ] Which tasks does each person want?

* [ ] Is each person’s stronger language the one used for explanations?
* [ ] Is [SudachiPy](https://github.com/WorksApplications/Sudachi) worth adding? It normalizes some contracted forms, such as ちゃあ → ては. Try it after stage 4 if missed slurred forms are a common error.
