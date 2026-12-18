# Agents Watch

**See which agents are running, which ones need you, and what happens next.** Agents Watch puts a live count in the macOS menu bar. Click it for a quick look or open the dashboard to follow each task from development to release.

**[Download for Mac ↓](https://github.com/Klukvas/agents-watch/releases/latest/download/Agents-Watch-macOS.zip)** · [Release notes](https://github.com/Klukvas/agents-watch/releases) · [Build from source](#build-from-source)

macOS 15+ · Apple silicon and Intel · English and Russian · Local processing

![The Stages tab shows three active tasks, each with a progress bar, the current stage and the next step.](docs/preview.png)

*All screenshots use fictional projects and sample data.*

## Install

1. Download **Agents-Watch-macOS.zip** using the link above. The source archives on the release page contain code only.
2. Unzip it, drag **Agents Watch** into **Applications**, and open the app. If you're updating, quit the previous version first.
3. Start a task in any supported tool. The counter should update within a few seconds. You can close the dashboard and keep the menu bar counter running.

The app includes its own Python runtime. You can run it without Homebrew, SwiftBar, or a separate background service.

> [!IMPORTANT]
> The app has an ad hoc signature and has not been notarized by Apple. If macOS cannot verify the developer, confirm that you trust the download and its source. After trying to open it once, go to **System Settings → Privacy & Security** and look for **Open Anyway** next to Agents Watch. Stop if macOS reports malware or a damaged file. [Apple’s guide](https://support.apple.com/en-us/102445)

## Language

Open **Settings → Language** from the gear in the menu bar popover or dashboard. The default, **System**, uses Russian when Russian is the primary language in macOS and English otherwise.

Choose **English** or **Русский** to override the system language. The interface updates immediately and remembers your choice after you quit. Project names, task titles and steps you wrote keep their original wording.

## Read the counter

| Indicator | Meaning |
| --- | --- |
| **● 3** | Three workers are active. A parent session with active children doesn't add another worker to the count. |
| **◆** | At least one session needs your input or approval. |
| **○ 0** | No active workers are visible. |

One supported source is enough. Agents Watch detects sources automatically. In **Settings**, you can disable individual sources or hide task titles in the menu before sharing your screen.

| Source | What the monitor can see |
| --- | --- |
| Anthropic | Active coding sessions, child agents and published plans. Usage limits and input requests need the corresponding local hooks. |
| OpenAI | Active desktop replies, child chats and CLI runs started with `exec`. History depends on the local session databases. |
| Anysphere | Agent CLI runs using `-p` or `--print`. An idle editor window doesn't count as a worker. |

## Explore the dashboard

- **Overview** shows activity over 2, 8 or 24 hours. Agent time adds up across concurrent runs.
- **Stages** shows the current step and what comes next. If a worker publishes no plan, the app labels any estimate based on its role.
- **History** lets you search the last 30 days and filter failures by project, model or role. Desktop replies count separately.
- **Usage** breaks down measured tokens by project, task or worker. The first reading in a chat sets the baseline. Providers account for cached tokens differently.

The default refresh interval is five seconds. Choose 3, 5, 10 or 30 seconds in Settings. A short run can fall between refreshes unless the event log captures it.

### Follow a review in the factory log

Read from the bottom up. The first review of **Product details** requested changes. The worker fixed the issue, passed the second review and started a design check.

![The factory log shows a request for changes, the fix, a passing review and a design check in progress.](docs/factory-log.png)

### See where tokens went

The storefront used the most tokens this week. The top row shows how much went into fixes and how many tasks passed their first check. Switch from **Projects** to **Tasks** or **Workers** to see a different breakdown.

![Seven days of token usage across five projects, with a first-pass rate and a usage forecast.](docs/spending.png)

## Connect Morse

[**Morse**](https://github.com/Klukvas/morse) is an optional skill that coordinates development, independent reviews and releases. Agents Watch detects its scripts or local event log, then shows **Factory** and **Log**. You can also use the original `factory` installation.

When a task changes the interface, **Design** appears between review and QA. You can see whether the audit is pending, running, complete or blocked. A new code change clears the previous result. Backend-only tasks skip this stage.

If these views are missing, check **Settings → Factory** and confirm that the workflow is writing events. Forcing the views on cannot recreate missing events.

## Privacy and storage

Agents Watch reads processes owned by the current user, local session files and history databases. It may read log contents to identify stages and token usage. Processing stays on your Mac. The monitor needs no API keys and leaves agent settings alone.

Summaries and cached data live in `~/Library/Application Support/Agents Watch`. They may contain task names, project names and file paths. Notifications are off by default. Hiding a tab keeps its history.

To stop collection, choose **Quit** in the menu bar. To uninstall, move the app to the Trash. Delete the summaries folder separately if you also want to remove its history.

## Build from source

Use a Mac with Xcode and Swift 6.2 or newer. The first build needs internet access. Packaging uses the Xcode tools and system Python.

```bash
git clone https://github.com/Klukvas/agents-watch.git
cd agents-watch
./build.sh
open ".build/Agents Watch.app"
```

The build script downloads Python 3.14.11 from python.org, verifies the package checksum and signature, and extracts the runtime without installing it system-wide. It checks both CPU architectures, the app signature and library dependencies, then runs the collector in a temporary profile. Your copy in Applications stays untouched.

Run the collector tests with Python 3.10 or newer. They use only the standard library.

```bash
python3 -B -m unittest discover
```

To test language selection and fallback on macOS, run

```bash
mkdir -p .build
xcrun swiftc -parse-as-library native/Language.swift tests/LanguageTests.swift -o .build/LanguageTests
.build/LanguageTests
```

Browse the [native interface](native), [collector](agents_watch) and [packaging scripts](scripts). The bundled Python license is in `Contents/Resources/Python-LICENSE.txt` inside the app.

## Troubleshooting

If the counter stays at zero, check that the source is enabled, start a task and wait for the next refresh. If the task is still missing, [open an issue](https://github.com/Klukvas/agents-watch/issues/new) with your macOS version, processor, tool version and launch method. Leave out complete logs, credentials and private project names.
