# Put Ask on your mARScom station

Ask is a window on the station screen. You type a question, such as "Where is the button for a new
message?" An AI answers and outlines the button.

You set it up once, at the station's own keyboard and monitor.

## Read this first

- **The AI has full tools and works as you.** It can change anything on the station that you can,
  without asking first. That includes messages, records and settings.
- **It can transmit.** It can give the same transmit confirmations as you, and it can turn radio
  silence (EMCON) off. You are responsible for what your station transmits.
- **Anyone who can use the station screen, and any program on the station, can ask it to do this.**
- **What you ask goes to your AI company** (Anthropic or OpenAI): your question, the words on the
  screen, facts about your station, and anything the AI reads to answer. Do not use Ask if that
  must not leave your station.
- If your Claude account is connected to your mail, calendar or files, the AI on the station can use
  these too. To turn one off, disconnect it at <https://claude.ai/customize/connectors>.
- The AI can be wrong. Checking what it says and does is your responsibility. This is a
  recommendation, not a product, and it comes with no warranty.
- Your AI company charges you for the use.

If you do not accept this, stop here.

## You need

- A mARScom station that works, with internet.
- The user name and password of the station computer.
- A mouse (it helps on the sign-in page).
- A paid Claude plan: Pro or higher (the free plan does not work). For ChatGPT, see
  [Codex](#codex-in-place-of-claude).
- This page, open on a phone or printed, because the station screen is busy while you work.

## Set it up

**Ctrl+Alt+F1** shows the station screen at any time. **Ctrl+Alt+F2** brings you back. The station
continues to work all the time.

1. On the station screen, hold **Ctrl** and **Alt** and press **F2**. A black screen asks for a
   login. Type your user name, press **Enter**, type your password, press **Enter**. The password
   does not show while you type.
2. Type these two lines. Press **Enter** after each. Capital letters, spaces and signs must be the
   same as here.

   ```sh
   git clone https://github.com/Alex-Pennington/mARScom-ask
   sh mARScom-ask/start
   ```

   If it says "Could not resolve host", check the first line and type it again.

   If Claude is not on the station, this installs it. That can take some minutes.
3. **Sign in.** Press **Enter** when it says so. Firefox (a web browser) fills the screen. Sign in to
   Claude there. Firefox closes by itself when the sign-in is done. If it stays open, hold **Ctrl**,
   press **Q**, then press **Enter**. Type nothing on the black screen where it says
   "Paste code here".
4. **Start Claude.** Press **Enter** when it says so. Claude can ask a few questions the first time.
   Press **Enter** for the colors and the notes. When it asks if you trust the folder, and when it
   warns about "Bypass Permissions mode", press the **Down arrow** to select **Yes**, then
   **Enter**. If you select No, Claude closes: type `sh mARScom-ask/start` again.
5. Claude now installs Ask. Wait until it says that Ask is installed and answered a test question.
   This takes a minute or more. The station is now in radio silence (EMCON). That is normal.
6. Type `/exit` and press **Enter**. Type `exit` and press **Enter** to log out. Press
   **Ctrl+Alt+F1**.

## Ask

1. On the station screen, press **?**, then the **Left arrow**. This is Ask.
2. Type a question and press **Enter**. Stay on this window while it waits.
3. If the answer names a button, press **Esc**. You are back on your screen, and the button is
   outlined.

Try: "Where is the button for a new message?" "Why does nothing send?" "How do I see old messages?"

To end radio silence, press **F11**. Read what it says, then press **y**.

You can type these in the Ask window too: "Update Ask." "Ask does not work right, repair it."
"Remove Ask from this station." If it says **still working**, ask "is it done?" a few minutes later.

**The sign-in ends after a time.** Then Ask stops answering. Do step 1, then type:

```sh
sh mARScom-ask/start signin
```

## If it does not work

First do step 1. Then:

| What you see | What to do |
| --- | --- |
| "A program named curl is missing" | Type the line it shows. Then `sh mARScom-ask/start`. |
| It needs cage and Firefox | Type the line it shows. Then `sh mARScom-ask/start`. |
| "destination path already exists" | That is normal the second time. Type the second line. |
| Firefox closed and the sign-in did not finish | Hold **Ctrl**, press **C**. Type `sh mARScom-ask/start`. |
| Ask says that the AI program did not answer | Type `sh mARScom-ask/start signin`. |
| Ask says that help cannot be reached | Type `sh mARScom-ask/start` and say "Ask does not work, repair it". |

`sh mARScom-ask/start` also works later, when you want the AI's help with Ask.

## Codex in place of Claude

Codex works with a ChatGPT plan. **It is not tested yet with a real account.** You need a phone or
another computer to sign in.

1. **Before you start**, on the phone, open the security settings of ChatGPT and turn on sign-in with
   a device code.
2. The second line is `sh mARScom-ask/start codex`.
3. The station shows a short web address and a short code. Open the address on the phone, sign in and
   type the code there. You type no code at the station.
4. If Codex asks whether you trust the folder, say yes.

To sign in again: `sh mARScom-ask/start codex signin`.

## Other notes

- **Station with no monitor:** log in to it as you normally do and type the two lines. You can copy
  and paste there.
- **Station with a desktop:** open **Terminal** and type the two lines.
- A Claude Console account (pay for each use) is not covered by these steps.
- Your AI follows the notes in [CLAUDE.md](CLAUDE.md). The steps to install or remove Ask by hand are
  there too.
