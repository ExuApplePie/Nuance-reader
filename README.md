# Nuance reader

A small app that explains what a line of Japanese or English really means: slang, set phrases, contracted forms and tone. Later, it will also check how a message is likely to land before you send it.

**Status:** a working skeleton. Read, People, Phrase list and Health work. "Check a message" has its page and logic, but is not connected to an AI yet.

- [Engineering design](docs/design.md)
- [Diagrams and app screens in English](docs/diagrams/en/README.md)
- [図と画面（日本語）](docs/diagrams/ja/README.md)

## Start the app

You need Python 3.10 or newer and a free API key from [Google AI Studio](https://aistudio.google.com/apikey).

```
git clone https://github.com/ExuApplePie/nuance-reader.git
cd nuance-reader
python -m venv .venv
```

Turn on the virtual environment:

- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- macOS or Linux: `source .venv/bin/activate`

Then install the packages and start the app. It opens in your browser:

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Without a key, the app only shows example answers. For real ones, copy `.env.example` to `.env`, paste your key into it, and start the app again. Press Ctrl+C in the terminal to stop it.

Set `NUANCE_LANGUAGE=ja` in `.env` to start in Japanese. The app explains lines in whichever language it is showing.

## Find your way around

| Folder | What is in it |
| --- | --- |
| `app/` | The pages. All labels, in both languages, are in `app/text.py` |
| `engine/` | The steps of a lookup, and the checks on each answer |
| `parts/` | The AI client, phrase list, storage and logs |
| `prompts/` | What the AI is told. Plain text, easy to edit |
| `data/` | The shared phrase list and the test lines |
| `tests/` | Run with `python -m pytest`, after `pip install -r requirements-dev.txt` |

Arrows only point down: `app` uses `engine`, and `engine` uses `parts`, never the other way.

**Easy places to start:** a wording fix in `prompts/read.md`, a label in `app/text.py`, or a rule in `engine/checks.py` with its test in `tests/test_checks.py`.

When the app adds or confirms a phrase, it changes `data/phrases.csv`. Commit that file to share the change. Your history, relationship cards and logs stay on your computer.

## Test from the terminal

```
python scripts/try_gemini.py "I'm down." --context "Want to get ramen?" --explain-in ja
```

The script asks Gemini Helium first. If there is no answer after 3 seconds, it also asks Gemini 4 Hydrogen, and uses the first good answer. To use only one, add `--model gemini-helium`. To see which is fastest for you, run `python scripts/try_gemini.py --compare`. It sends 3 requests.

Each person uses their own key. `.env` is ignored by Git, so the key stays on your computer.

**Do not paste private messages.** Google may use free-tier text to improve its products.

### Run the test lines

Write your lines and their true meanings in `data/cases/en.toml` (English) and `data/cases/ja.toml` (Japanese). Then run:

```
python scripts/run_cases.py
```

It asks the models the same way as the script above, three lines at a time, and writes a report in `results/` that shows which model answered. Add `--model gemini-helium` to test one model on its own. Open the report, compare the AI's answer with the true meaning, and mark each one right, partly right or wrong.

## アプリの始め方（日本語）

Python 3.10以上と、[Google AI Studio](https://aistudio.google.com/apikey)の無料APIキーが必要です。

1. 上のコマンドでリポジトリをコピーし、仮想環境を作って有効にします。
2. `pip install -r requirements.txt` を実行します。
3. `.env.example` をコピーして `.env` という名前にし、自分のキーを貼り付けます。
4. 日本語で使うときは、`.env` の `NUANCE_LANGUAGE=en` を `ja` に変えます。
5. `streamlit run streamlit_app.py` を実行すると、ブラウザでアプリが開きます。

キーがなくても、見本の答えで画面を試せます。

**テスト用の文**は `data/cases/ja.toml` に、本当の意味と一緒に書きます。`python scripts/run_cases.py` を実行すると、`results/` に結果が出ます。AIの答えと本当の意味を比べて、right（合っている）、partly right（一部違う）、wrong（違う）のどれかに印を付けます。

キーは1人ずつ自分のものを使います。`.env` はGitに入らないので、キーは自分のPCだけに残ります。

**個人的なメッセージは入力しないでください。** 無料版に送った文章は、Googleの製品の改善に使われることがあります。
