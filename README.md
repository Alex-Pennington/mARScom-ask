# Put Ask on your mARScom station

Ask is a window on the station screen. You type a question, such as "Where is the button for a new
message?" An AI answers it and outlines the button. You do the steps below once, at a terminal. A
terminal is a screen where you type lines and press Enter.

**You need**

- A mARScom station that is installed and runs, with internet.
- An AI account that you pay for: a Claude plan (Pro or higher; the free plan does not work) or a
  Claude Console account, or a ChatGPT plan or an OpenAI key.
- A second computer or a phone with a web browser, to sign in.

## 1. Open a terminal on the station

If the monitor shows only the station screen, hold **Ctrl** and **Alt** and press **F2**. Type your
user name, Enter, then your password, Enter. The password does not show while you type.
**Ctrl+Alt+F1** goes back to the station screen. If your station has a desktop, open **Terminal**
from the menu.

**Easier, and needed for Claude: type from your own computer**, where you can copy and paste. On the
station, type these two lines. The second shows the station's address, such as `192.168.1.23`.

```sh
sudo apt install -y openssh-server
hostname -I
```

Then on your own computer open PowerShell (Windows) or Terminal (Mac) and type this, with your
station user name and that address. Type `yes` if it asks, then your password.

```sh
ssh NAME@192.168.1.23
```

## 2. Install one AI program and sign in

Type the lines for **one** of the two.

**Claude Code**

```sh
curl -fsSL https://claude.ai/install.sh | bash
source ~/.profile
claude auth login
```

It shows a web address on one line. Copy all of it into the browser on your own computer and sign
in. Copy the code that the page gives you, paste it at the terminal and press Enter.

**Codex** (not tested yet with a real account; Claude Code is)

```sh
curl -fsSL https://chatgpt.com/codex/install.sh | sh
source ~/.profile
codex login --device-auth
```

First turn on "device code" sign-in in your ChatGPT security settings. The terminal shows a short
web address and a code. Open the address on your own computer or phone, sign in and type the code.
With an OpenAI key in place of a plan, see [the maker's page](https://developers.openai.com/codex/auth).

## 3. Get this folder and start your agent in it

```sh
git clone https://github.com/Alex-Pennington/mARScom-ask.git
cd mARScom-ask
claude --permission-mode bypassPermissions
```

For Codex the last line is `codex --dangerously-bypass-approvals-and-sandbox`.

These words let the AI work without asking you before each step. The first time, Claude shows a few
screens. Press **Enter** to keep the colors and to pass the notes. If it asks you to sign in again,
do as in step 2.

**Two of Claude's questions start on "No"**: whether you trust this folder, and a warning about
"Bypass Permissions mode". To say yes, press the **Down arrow**, then **Enter**. Do so only if you
accept what [is written below](#read-this-before-you-start). If you press only Enter, Claude closes:
type the last line again. Codex asks whether you trust the folder: answer yes.

## 4. Say what you want

Type this and press Enter:

> put Ask on my station

It works for a minute or more. **It worked** when it says that Ask is installed and answered a test
question. It also tells you that the station is now in **EMCON** (radio silence), because the
station's message program started again. Then type `/exit`.

## 5. Ask

Go to the station screen (**Ctrl+Alt+F1**). Press **?**, then the **Left arrow**. That is Ask. Type a
question and press Enter. Stay on this window while it waits. When the answer names a button, press
**Esc**: you are back on your screen, with the button outlined and numbered. **F11** ends radio silence.

Try: "Where is the button for a new message?" · "How do I answer a message?" · "Why does nothing
send?" · "What does EMCON mean?" · "How do I add a station to the address book?" · "How do I see
old messages?"

To ask more about an answer, type it while the answer is still on the screen. When you leave the window
and come back, a new conversation starts.

You can also ask it to do things, in the same window: "Update Ask." "Ask does not work right,
repair it." "Remove Ask from this station." If an answer takes long, the screen says **still
working**. Ask "is it done?" a few minutes later.

## If it does not work

- `claude: command not found` or `codex: command not found`: type `source ~/.profile`, or log out
  and in again.
- The Ask window says help cannot be reached, or `help-unit is not set`: at the terminal, type
  `cd ~/mARScom-ask`, start your agent as in step 3 and say "Ask does not work, repair it".
- The answer says the AI program did not answer: sign in again (step 2).

**By hand**, if the agent cannot do it (with Codex, put `codex` in place of `claude` below):

```sh
cd ~/mARScom-ask
mkdir -p ~/.config/mars-ask ~/.config/systemd/user
echo MARS_ASK_AGENT=claude > ~/.config/mars-ask/env
cp mars-ask.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now mars-ask
echo 'help-unit = alpha-1  # added for Ask' >> ~/.config/phoenix-nest-mars/appliance.conf
systemctl --user restart appliance-core
```

If that file already has a `help-unit` line, leave out the line that adds one. To remove Ask by
hand, see "Remove Ask" in [CLAUDE.md](CLAUDE.md).

## Read this before you start

- **The AI has full tools and works as you.** It can change anything on the station that you can,
  without asking first. That includes the messages, the records and the settings.
- **It can give the same transmit confirmations that you can, and it can turn radio silence (EMCON)
  off.** You are responsible for what your station transmits.
- **Whoever can use the station screen, or any program on the station, can ask it to do these things.**
- **What you type and what the Ask window sends go to your AI company** (Anthropic or OpenAI). That
  is your question, the words on the screen, facts about your station, and anything the AI reads on
  the computer to answer. Do not let it read what must not leave your station.
- The answers are advice, and they can be wrong. Learning your station and checking what the AI does
  is your responsibility. This is a recommendation, not a product, and it comes with no warranty.
- Your AI company charges you for the use.
