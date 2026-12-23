# Nuance reader

A small app that explains what a line of Japanese or English really means: slang, set phrases, contracted forms and tone. Later, it will also check how a message is likely to land before you send it.

**Status:** stage 1, testing the Gemini API. There is no app yet.

- [Engineering design](docs/design.md)
- [Diagrams and app screens in English](docs/diagrams/en/README.md)
- [図と画面（日本語）](docs/diagrams/ja/README.md)

## Try the Gemini API

You need Python 3.10 or newer and a free API key from [Google AI Studio](https://aistudio.google.com/apikey).

```
git clone https://github.com/ExuApplePie/nuance-reader.git
cd nuance-reader
python -m venv .venv
```

Turn on the virtual environment:

- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- macOS or Linux: `source .venv/bin/activate`

Then install the packages, copy `.env.example` to `.env`, and paste your key into `.env`:

```
pip install -r requirements.txt
python scripts/try_gemini.py
```

With no arguments, it explains one Japanese line in English and one English line in Japanese. To try your own:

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

The test is in Python because it is the quickest way to check the API. Python or C# for the app itself is still undecided.

## Gemini APIを試す（日本語）

Python 3.10以上と、[Google AI Studio](https://aistudio.google.com/apikey)の無料APIキーが必要です。

1. 上のコマンドでリポジトリをコピーし、仮想環境を作って有効にします。
2. `pip install -r requirements.txt` を実行します。
3. `.env.example` をコピーして `.env` という名前にし、自分のキーを貼り付けます。
4. `python scripts/try_gemini.py` を実行します。

**テスト用の文**は `data/cases/ja.toml` に、本当の意味と一緒に書きます。`python scripts/run_cases.py` を実行すると、`results/` に結果が出ます。AIの答えと本当の意味を比べて、right（合っている）、partly right（一部違う）、wrong（違う）のどれかに印を付けます。

キーは1人ずつ自分のものを使います。`.env` はGitに入らないので、キーは自分のPCだけに残ります。

**個人的なメッセージは入力しないでください。** 無料版に送った文章は、Googleの製品の改善に使われることがあります。
