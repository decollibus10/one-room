# OneRoom

**Our mission is to help people go from a conversation to something they can use, share or sell, with control over what their AI can do.**

We’re building OneRoom so you can chat with people and AI, open a mini-app called a room and keep working together. Roomie is the assistant. Shared Memory is the idea behind carrying selected project context from one conversation to the next.

[Visit OneRoom](https://1room.dev) · [Try the offline Roomie example](roomie/README.md) · [Explore the Shared Memory pilot](rooms/memoryroom/README.md)

This repository preserves the earlier public implementation. The demos below do not provide a live marketplace, payments or an operating system. Apache 2.0 covers only the standalone Roomie toolkit.

## What you can try

- **Free tracker:** on [1room.dev](https://1room.dev), tell Roomie what you need to keep track of. It's free, with no account, email or card. What you save inside a room stays in that browser. An AI at Cloudflare reads what you type in the Ask Roomie box, so leave out private details.
- **Founding pilot:** DM [@CDeCollibus](https://x.com/CDeCollibus) on X and say which AI tools you use. Christian sets up a live call and shows you Shared Memory on your own project.
- **Earlier public code:** the sections below include an offline Roomie demo and the earlier Shared Memory pilot, which has an MCP interface and can be run locally.

For collaborations, integrations, or a pilot, contact Christian on X: [@CDeCollibus](https://x.com/CDeCollibus).

---

## Earlier public version

### Try the Roomie demo

Roomie runs on your own computer with Python 3.10 or newer.

- It uses example data, not your personal information.
- No API key or paid AI account is needed.

```sh
cd roomie
python3 -I harness.py run --allow=numbers.sort < demo.json
```

[Full Roomie guide →](roomie/README.md)

### Run the Shared Memory pilot locally

```bash
export ONEROOM_ADMIN_TOKEN='choose-a-long-owner-token'
python -m memoryroom demo
python -m memoryroom serve
```

Then open http://127.0.0.1:8765/ to see the locked room, or http://127.0.0.1:8765/admin to create an invite. Details are in [rooms/memoryroom/README.md](rooms/memoryroom/README.md).

### For developers

- `roomie/`: the offline Roomie harness, its tests, and a synthetic example.
- `memoryroom/`: the Shared Memory pilot server, including an MCP (Model Context Protocol, a standard way to plug tools into AI apps) interface and a kill switch.
- `rooms/`, `stages/`, `_shared/`: project notes and planning contracts.
- `widget/oneroom-widget.html`: a widget prototype.
- Tests: see `.github/workflows/tests.yml`.

### What's next?

The voice-first website builder mentioned in earlier descriptions is not part of the working Roomie example. The current product is described at [1room.dev](https://1room.dev).

### Learn more

- [Historical project overview](CONTEXT.md)
- [Contribute to Roomie](https://github.com/decollibus10/one-room/issues/9)
- [License](roomie/LICENSE): Apache 2.0 applies only to the Roomie toolkit, not the rest of OneRoom.

---

**Keywords:** OneRoom, 1room.dev, shared memory, agent memory, AI agents, AI coworkers, AI workspace, project context, MCP, Python
