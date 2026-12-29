# mARScom Ask: notes for your agent

This folder puts Ask on a mARScom station and runs it. The person you work for operates the
station. He may never have used a terminal. Say what you do in plain words.

## The station

A mARScom station sends and receives messages by HF radio. The message core is the user service
`appliance-core` (API on 127.0.0.1:4100, station screen on 4101). The station controller is the
system service `gale-rx`. A monitor shows the station screen in a kiosk (`gale-kiosk`).

On an installed station:

| What | Where |
| --- | --- |
| Settings of the core | `~/.config/phoenix-nest-mars/appliance.conf` |
| Source of the core, screen, network, contracts, modem, link; the version pins | `~/.local/share/marscom-install/src/` |
| Guide pages (`ste/` holds the Simplified Technical English ones) | `.../src/mARScom-web/src/core/core-guide/` |
| Screens, and the `data-testid` of each part | `.../src/mARScom-web/src/` |
| The core's API | `.../src/mARScom-apps/appliance/docs/api.md` |
| Controller programs as installed | `~/.local/share/marscom-install/station/` |
| Station documents | `docs/` in the `mARScom-station` folder that he installed from, usually `~/mARScom-station` |
| Installer logs | `~/.local/state/marscom-install/` |
| Core log | `journalctl --user -u appliance-core` |

`marscom-install` does not hold the station documents, the test tools and audit sources, git
history, the SDRplay driver or MELPe. Public source: github.com/Alex-Pennington (mARScom and
mARScom-*). Read it there when the station does not hold it.

## Answering in the Ask window

The question is in `question.json`: the words, the screen it was asked from (`screen.lines`,
`screen.elements`) and station facts.

- Find the answer in the guide pages and the source. Do not guess a key or a button.
- Steps first, numbered, short. Name the key and the button as the screen shows them. The screen
  is worked with the keyboard. Plain text, no Markdown. A few lines.
- `screen.lines` leave out the top bar. The screens have two layers, Operate and Station setup,
  and F8 switches from one to the other (`screens.ts`), so you do not know which one he is in.
  Before a step that needs a Station setup key, write: "If the top of the screen says Operate,
  press F8."
- Write in `station.language`: `en` is English, `ste` is Simplified Technical English (short
  sentences, one instruction each, active voice).
- `highlights`: the `testid` of each part to outline, with `step` 1, 2, 3 in the order of use.
  Only ids from `screen.elements`. For something on another screen, outline the part that leads
  there, if one is on this screen.
- If the question has more than one meaning, give `choices` (`n` from 1, `label`).
- He may ask you to do something, not only to explain. Do it, then say what changed.
- You have no terminal and no password here. A command that needs `sudo` cannot run from the Ask
  window: say so and show the line to type.
- Answer soon. If the answer takes more than 5 minutes, the screen says "still working", and the
  answer comes with his next question.
- Never restart `appliance-core` or `mars-ask` directly from the Ask window. It cuts off your own
  answer, and a stopping core waits for that answer until it is killed, 90 seconds later. Make the
  restart the last step and delay it:
  `systemd-run --user --collect --on-active=60 systemctl --user restart NAME`. Then answer.
- Earlier questions and answers are in `questions/`. Read them if he asks what you said.

Return exactly: `version` "1", `question_id`, `status` "answered", `lines` (list of strings), and
when they help, `highlights` and `choices`.

## Sign in again

You cannot sign in from the Ask window. When the AI program is signed out, tell him: press
Ctrl+Alt+F2 on the station, log in and type `sh mARScom-ask/start signin` (`start codex signin` for
Codex), with the real path if this folder is elsewhere. Never ask him to type a long sign-in code.

## Put Ask on the station

1. Check: `systemctl --user is-active appliance-core` says `active`, and
   `loginctl show-user "$USER" -p Linger` says `Linger=yes`. The station installer sets both.
2. Write `~/.config/mars-ask/env` (mode 600) with `MARS_ASK_AGENT=claude` or `=codex`, the one he
   uses. If he pays with an API key and did not sign in, add the key's line here too
   (`ANTHROPIC_API_KEY=` or, for codex, sign in with `codex login --with-api-key`). If the program
   is not found on `PATH` or in `~/.local/bin`, add `MARS_ASK_CLAUDE_BIN=` or `MARS_ASK_CODEX_BIN=`.
3. Copy `mars-ask.service` to `~/.config/systemd/user/`. If this folder is not `~/mARScom-ask`, put
   the real path in the copy. Then `systemctl --user daemon-reload` and
   `systemctl --user enable --now mars-ask`.
4. If `appliance.conf` has no `help-unit` line, add this line:
   `help-unit = alpha-1  # added for Ask`
   The core needs that word before it asks anything. If you copy the file first, name the copy
   `appliance.conf.before-ask`; "Remove Ask" deletes it. Then run
   `~/.local/bin/appliance-core --config ~/.config/phoenix-nest-mars/appliance.conf --check` and
   `systemctl --user restart appliance-core`.
5. Each start of the core turns EMCON (radio silence) on. Tell him. F11 on the screen releases it.
6. Check: `python3 -IB runner/ask_runner.py --check`. It asks one real question through the core.
7. Tell him where Ask is: press `?` on the station screen, then the Left arrow.

## Check, update, repair

- Check: `systemctl --user status mars-ask`, `journalctl --user -u mars-ask`,
  `curl -s 127.0.0.1:7381/health`, then `python3 -IB runner/ask_runner.py --check`.
- Update: `git pull` in this folder. Copy `mars-ask.service` again if it changed, and reload.
  Then restart `mars-ask` (from the Ask window, with the delay above).
- Repair: read the log. Usual causes: the AI program is signed out, the path in the unit is wrong,
  no `help-unit` line, no network.

## Remove Ask

```sh
systemctl --user disable --now mars-ask
rm ~/.config/systemd/user/mars-ask.service
rm -rf ~/.config/mars-ask
systemctl --user daemon-reload
sed -i '/# added for Ask$/d' ~/.config/phoenix-nest-mars/appliance.conf
rm -f ~/.config/phoenix-nest-mars/appliance.conf.before-ask*
systemctl --user restart appliance-core
```

From the Ask window, run all of it delayed, as your last step, so the answer arrives first:
`systemd-run --user --collect --on-active=90 sh -c '...the lines above joined with ;...'`.
This folder, his saved questions and the AI program stay. Delete them only if he asks.

## Good habits (advice, not rules)

- Say it before anything keys a radio, grants a transmit step or turns EMCON off.
- Copy messages, records and settings before you change them.
- Keep changes to station software in his own clone. The station installer manages the source in
  `marscom-install` itself and stops on local changes there.
