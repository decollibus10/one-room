# 🏠 OneRoom

**OneRoom ([1room.dev](https://1room.dev)) is a voice-first website builder and AI workspace for anyone who wants their own website or app without learning to code.** You describe what you want in plain words, and AI (artificial intelligence) helps build it.

🌐 [Visit OneRoom](https://1room.dev) · 🪟 [Windows early access](https://github.com/decollibus10/oneroom-early-access) · 💬 X: [@CDeCollibus](https://x.com/CDeCollibus)

> This is the earlier public version of OneRoom. The current OneRoom source is kept in a private repository.

## 💡 Why it matters

Building a website usually means templates, settings, or code. OneRoom's goal is to make building as simple as having a conversation: say what you want, see it take shape, and keep going by talking.

## ✅ What it does

- 🗣️ **Conversation-first building:** the goal is to build and run a website or app by talking with AI.
- 🤖 **Roomie demo:** a small working tool that helps AI agents (AI programs that carry out tasks) follow instructions, check their work, and avoid repeating the same task.
- 🧠 **Shared Memory pilot (invite-only):** a small hosted pilot where invited testers can save notes and let connected AI tools read them. Without an invite, the room stays locked.

## 🚀 How to try it

### 🤖 Try the Roomie demo

Roomie runs on your own computer with Python 3.10 or newer.

- It uses example data, not your personal information.
- No API key or paid AI account is needed.
- All 10 tests passed.

```sh
cd roomie
python3 -I harness.py run --allow=numbers.sort < demo.json
```

[Full Roomie guide →](roomie/README.md)

### 🧠 Run the Shared Memory pilot locally

```bash
export ONEROOM_ADMIN_TOKEN='choose-a-long-owner-token'
python -m memoryroom demo
python -m memoryroom serve
```

Then open http://127.0.0.1:8765/ to see the locked room, or http://127.0.0.1:8765/admin to create an invite. Details are in [rooms/memoryroom/README.md](rooms/memoryroom/README.md).

## 🔧 For developers

- `roomie/`: the offline Roomie harness, its tests, and a synthetic example.
- `memoryroom/`: the Shared Memory pilot server, including an MCP (Model Context Protocol, a standard way to plug tools into AI apps) interface and a kill switch.
- `rooms/`, `stages/`, `_shared/`: project notes and planning contracts.
- `widget/oneroom-widget.html`: a widget prototype.
- Tests: see `.github/workflows/tests.yml`.

## 🚧 What's next?

The AI website builder, voice controls, and connections to real AI models are still in development and aren't part of the working Roomie example. OneRoom is a work in progress.

## 📚 Learn more

- [Project overview](CONTEXT.md)
- [Give feedback](roomie/README.md)
- [License](roomie/LICENSE): Apache 2.0 applies only to the Roomie toolkit, not the rest of OneRoom.

---

🏷️ **Keywords:** OneRoom, voice-first, voice AI, AI website builder, website builder, no-code, AI workspace, AI agents, conversational AI, MCP, shared memory, Python
